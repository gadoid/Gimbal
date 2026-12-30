/**
 * CaseComposer — RunDialog v2 对接(方案工作台阶段③;执行设计 §1.5 后
 * 装配派生读 useRunAssembly 的服务端 draft 快照,测试同步 mock 4 路取数):
 * - 打开/关闭/confirm 主链路:schemes 直连 listRunSchemes(V2,default 置顶),
 *   lastRunOverlay/preset/契约 props 退役(整块删除);confirm 溯源带
 *   schemeId/schemeName(Task 1);
 * - serviceRows = 声明 ∪ 引用并集(steps 引用未声明 → declaredUrl null);
 * - confirm 新签名:serviceBindings 原样上送,RunRequest 无 env,退役键
 *   (prefix/mergePolicy/auths/injectCredentials)不出现;
 * - stepTo=0 合法(0-based halt 索引,首步后停)不被 falsy 过滤;
 * - saveAsScheme → createRunScheme POST + 重取 listRunSchemes 整表替换;
 * - 深链 ?runScheme=rs-xxx → 打开弹窗并预选,query 即清(防刷新重复弹)。
 *
 * 建件/mock 结构抄 CaseComposer.poolrail.test.ts(vi.hoisted + 构造器 impl
 * 工厂 mock 防 vi.restoreAllMocks 清实现;scenario-composer 走 spyOn)。
 * 交互走真实 DOM(顶栏运行按钮 + RunDialog 控件),弹层 Teleport 以
 * stubs: { teleport: true } 收回到 wrapper 内(RunDialog 兄弟测试同款)。
 */
import { afterEach, describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import CaseComposer from '@/views/CaseComposer.vue'
import { useAuthStore } from '@/stores/auth'
import * as api from '@/api/scenario-composer'
import * as runsApi from '@/api/runs'
import type { EffectiveConfigPreview, PreviewRequest } from '@/api/runs'
import { scenarioCaps } from '@/utils/rowActions'
import type { PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import type { Scenario } from '@/types/scenario-composer'
import { _resetEndpointFullCacheForTest } from '@/composables/useEndpointFull'

const mockRoute: { params: { scenarioId: string }; query: Record<string, string> } = {
  params: { scenarioId: 'sc-demo' },
  query: {},
}
const routerMock = vi.hoisted(() => ({
  push: vi.fn(),
  replace: vi.fn().mockResolvedValue(undefined),
}))
vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return {
    ...actual,
    useRoute: () => mockRoute,
    useRouter: () => routerMock,
  }
})

vi.mock('@/api/constants', () => ({
  list: vi.fn(() => Promise.resolve({ items: [], total: 0, page: 1, pageSize: 200 })),
  listAll: vi.fn(() => Promise.resolve([])),
  create: vi.fn(),
  patch: vi.fn(),
  remove: vi.fn(),
}))
vi.mock('@/api/auth_sessions', () => ({
  list: vi.fn(() => Promise.resolve({ items: [], total: 0, page: 1, pageSize: 200 })),
  listAll: vi.fn(() => Promise.resolve([{ alias: 'qa1' }])),
}))
/** M2a S6:RunConfigPanel 自取别名注册表(绑定候选面);qa1 = fin-service
 *  的同基别名,绑定下拉的选项来源。 */
vi.mock('@/api/service-aliases', () => ({
  listAllAliases: vi.fn(() => Promise.resolve([
    { aliasName: 'fin-service', baseService: 'fin-service', slot: null,
      kind: 'plate' as const, createdAt: '', updatedAt: '' },
    { aliasName: 'qa1', baseService: 'fin-service', slot: null,
      kind: 'plate' as const, createdAt: '', updatedAt: '' },
  ])),
}))

/** 预检通过的最小结论(第三步第二片:弹窗确认前先预检) */
const PRECHECK_PASS: PrecheckResult = {
  scenarioId: 'sc-demo', schemeId: 'rs-dft', found: true, schemeFound: true,
  schemeValid: true, deadDatasetIds: [], danglingEntryIds: [], unboundServices: [],
}

/** V2 fixture:listRunSchemes 保证 default 置顶 */
const DEFAULT_SCHEME: SchemeV2 = {
  schemeId: 'rs-dft', name: '默认方案', isDefault: true,
  dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
  options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
}
const SCHEME_B: SchemeV2 = {
  schemeId: 'rs-002', name: '冒烟', isDefault: false,
  dataSetSelection: [{ datasetId: 'ds-1', rowIndexes: [0] }],
  injectionEntryIds: [], serviceBindings: { 'fin-service': { alias: 'qa1' } },
  options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
}

function sampleScenario(): Scenario {
  return {
    // 行能力位(授权体系切片 2c 起缺位即只读):夹具请求者可编辑、可运行
    capabilities: scenarioCaps({ edit: true, run: true }),
    meta: {
      scenarioId: 'sc-demo',
      name: '订单创建 e2e',
      description: '',
      module: '订单',
      priority: 1,
      author: 'qa',
      owner: 'qa',
      tags: [],
      system: ['fin'],
      version: 'v0.1.0',
      expire: false,
      createTime: '2026-01-01T00:00:00Z',
    },
    steps: [{ call: { service: 'fin-service', method: 'POST', path: '/x' } }] as Scenario['steps'],
    orchestration: { steps: [], resourceMeta: {} },
    dataSetCount: 0,
    stepCount: 1,
    tags: [],
  }
}

function mountPage() {
  // teleport stub 把 RunDialog 弹层收回到 wrapper 内(find 可达)。ElementPlus
  // 的 popper 组件(ScenarioExportMenu 的 el-dropdown、Meta 的 el-select)
  // 与 teleport stub 叠加会在 jsdom 下递归更新爆表 — 与本对接无关,一并 stub。
  return mount(CaseComposer, {
    global: {
      plugins: [createPinia()],
      stubs: { teleport: true, ScenarioExportMenu: true, CaseComposerMeta: true },
    },
  })
}

/** 建件:getScenario 回样例场景(steps 引用 fin-service,config 未声明 service) */
async function mountComposerWithDraft() {
  vi.spyOn(api, 'getScenario').mockResolvedValue(sampleScenario())
  const w = mountPage()
  await flushPromises()
  return w
}

/** 项目场景版:场景属普通项目 5(auth store 里有它)—— 凭证来源下拉
 *  (runProjectId != null)与执行配置选择器才渲染。方案卡快捷运行转弹窗
 *  (第三步第二片)只会发生在项目区。 */
function mountProjectPage() {
  const pinia = createPinia()
  setActivePinia(pinia)
  useAuthStore().projects = [
    { id: 5, name: '协作项目', kind: 'normal', role: 'member', isDefault: false }] as never
  vi.spyOn(api, 'getScenario').mockResolvedValue({ ...sampleScenario(), projectId: 5 })
  vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({
    assertion_registry: { entries: [] },
  } as any)
  return mount(CaseComposer, {
    global: {
      plugins: [pinia],
      stubs: { teleport: true, ScenarioExportMenu: true, CaseComposerMeta: true },
    },
  })
}

/** 打开运行弹层(顶栏「运行」按钮 — canRun: scenario 已载入 + steps>0) */
async function openRunDialog(w: ReturnType<typeof mount>) {
  const runBtn = w.find('header .primary-btn')
  expect(runBtn.attributes('disabled')).toBeUndefined()
  await runBtn.trigger('click')
  await flushPromises()
  const dlg = w.findComponent({ name: 'RunDialog' })
  expect(dlg.exists()).toBe(true)
  return dlg
}

beforeEach(() => {
  mockRoute.query = {}
  routerMock.push.mockReset()
  routerMock.replace.mockClear()
  vi.restoreAllMocks()
  vi.spyOn(api, 'listDataSets').mockResolvedValue([])
  vi.spyOn(api, 'listRunSchemes').mockResolvedValue([DEFAULT_SCHEME, SCHEME_B])
  vi.spyOn(api, 'createRunScheme').mockResolvedValue(
    { ...SCHEME_B, schemeId: 'rs-new', name: '回归集' } as any)
  // 装配公共体(useRunAssembly)开窗 4 路取数之一:draft 承载 serviceRows
  // / authOptions 派生(执行设计 §1.5 收编后,派生读服务端 draft 快照,
  // 不再读本页 definition)— 与 sampleScenario 同构:steps 引用
  // fin-service 且 config 未声明,期望并集行 declaredUrl=null。
  vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({
    definition: {
      kind: 'scenario', scenarioId: 'sc-demo',
      config: { services: {}, users: {} },
      steps: [{ call: { service: 'fin-service' } }],
    },
    orchestration: { steps: [], resourceMeta: {} },
    assertion_registry: { entries: [] },
  } as any)
})

describe('CaseComposer — RunDialog v2 对接(阶段③)', () => {
  it('打开弹窗装配:schemes 直连 listRunSchemes(V2 default 置顶)+ serviceRows 并集;overlay 已退役', async () => {
    const w = await mountComposerWithDraft()
    const dlg = await openRunDialog(w)

    expect(api.listRunSchemes).toHaveBeenCalledWith('sc-demo')
    expect(dlg.props('schemes')).toEqual([DEFAULT_SCHEME, SCHEME_B])
    expect(dlg.props('initialSchemeId')).toBeNull()        // 非深链入口
    // 方案/绑定行装配:steps 引用未声明的 service → declaredUrl null
    //(RunDialog 标红可救燃)
    expect(dlg.props('serviceRows')).toEqual([
      { service: 'fin-service', declaredUrl: null },
    ])
    w.unmount()
  })

  it('onRunConfirm 转发 serviceBindings + 溯源两键,无 env、不含退役键', async () => {
    const runScenario = vi.fn().mockResolvedValue({ runId: 'r-1', executionId: 1 })
    vi.spyOn(api, 'runScenario').mockImplementation(runScenario)
    // 第三步第二片:运行弹窗确认前先预检,结论「通过」运行键才可用
    const precheckRun = vi.spyOn(api, 'precheckRun').mockResolvedValue([PRECHECK_PASS])
    const w = await mountComposerWithDraft()
    const dlg = await openRunDialog(w)

    // 默认方案态绑定行平铺(不折叠),select 直接可寻址
    await dlg.find('.rd-bind-user').setValue('qa1')
    await flushPromises()                                  // 预检落定 → 运行键可用
    expect(dlg.find('[data-testid="run-precheck-state"]').text()).toContain('检查通过')
    await dlg.find('[data-testid="run-confirm"]').trigger('click')
    await flushPromises()

    // 预检入参与发起同源:同一个方案、同一份绑定(改完绑定那一次)。按内容
    // 找而不数次数:本文件用 stubs: { teleport: true } 收回弹层,这个桩在壳
    // (RunDialog)每次重渲染时都会重建子树,面板跟着重挂 —— 真实的 Teleport
    // 是原地 patch,不会重挂;重挂后的那次预检是测试环境的现象,不是产品的
    expect(precheckRun.mock.calls.some(([items]) => JSON.stringify(items) === JSON.stringify([{
      scenarioId: 'sc-demo', schemeId: 'rs-dft',
      serviceBindings: { 'fin-service': { alias: 'qa1' } },
      credentialSource: 'personal',
    }]))).toBe(true)
    expect(runScenario).toHaveBeenCalledTimes(1)
    const body = runScenario.mock.calls[0][0]
    expect(body.scenarioId).toBe('sc-demo')
    expect(body.schemeId).toBe('rs-dft')                  // 溯源:默认方案两态都带
    expect(body.schemeName).toBe('默认方案')
    expect('env' in body).toBe(false)
    expect(body.serviceBindings).toEqual({ 'fin-service': { alias: 'qa1' } })
    expect('prefix' in body || 'mergePolicy' in body || 'auths' in body
      || 'injectCredentials' in body).toBe(false)
    w.unmount()
  })

  it('stepTo=0 原样上送(0 是合法 halt 索引,不被 falsy 过滤)', async () => {
    const runScenario = vi.fn().mockResolvedValue({ runId: 'r-0', executionId: 2 })
    vi.spyOn(api, 'runScenario').mockImplementation(runScenario)
    vi.spyOn(api, 'precheckRun').mockResolvedValue([PRECHECK_PASS])
    const w = await mountComposerWithDraft()
    const dlg = await openRunDialog(w)

    // stepCount=1:下拉含「运行全部(null)」与「第 1 步后停止(0)」
    await dlg.find('.adv-select').setValue('0')
    await flushPromises()
    await dlg.find('[data-testid="run-confirm"]').trigger('click')
    await flushPromises()

    const body = runScenario.mock.calls[0][0]
    expect(body.runOptions?.step_to).toBe(0)
    w.unmount()
  })

  it('契约面在途 → 契约依赖条目不进 deadEntryIds;落定后收窄判死(与 RunPanelHost 同款掩空)', async () => {
    // deadEntryIds 是 RunDialog v2 自建方案失效判定的输入:契约未回填时
    // 不得把「尚未判定」当「判死」(否则锚定该条目的方案误报失效)。
    // 本页 draft 通常先就绪,但首访/慢 plate 下 /full 仍在飞 — 信号必须照样送达。
    const { _resetEndpointFullCacheForTest } = await import('@/composables/useEndpointFull')
    _resetEndpointFullCacheForTest()
    const sc = sampleScenario()
    ;(sc.steps[0] as any).endpoint = 'ep-cc'
    ;(sc.steps[0] as { call: Record<string, unknown> }).call = {
      kind: 'call', protocol: 'http',
      service: 'fin-service', method: 'POST', path: '/x',
    }
    vi.spyOn(api, 'getScenario').mockResolvedValue(sc)
    // 在途面 = 「被条目引用到的端点」(useInjectableSurface 的唯一消费面):
    // 无条目引用则该端点不影响任何死判定,也就无所谓在途 —— 锚一条契约
    // 依赖条目(路径 body 里没有,只能靠声明面活)把 ep-cc 带进判定面。
    vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({
      assertion_registry: { entries: [
        { id: 'inj-carry', name: 'carry 偏离',
          path: { stepIndex: 0, source: 'body', jsonpath: '$.carry_x' }, value: 1, asserts: [] },
      ] },
    } as any)
    let resolveFull!: (v: unknown) => void
    vi.spyOn(api, 'getFullEndpoint')
      .mockReturnValue(new Promise((res) => { resolveFull = res }) as any)

    const w = mountPage()
    await flushPromises()
    const dlg = await openRunDialog(w)
    expect(api.getFullEndpoint).toHaveBeenCalledWith('ep-cc')
    // 在途:契约依赖条目不判死(掩空决策上移到宿主 —— deadEntryIds 里没有它)
    expect(dlg.props('deadEntryIds')).not.toContain('inj-carry')
    resolveFull({ id: 'ep-cc', request: { declarations: [] } })
    await flushPromises()
    expect(dlg.props('deadEntryIds')).toContain('inj-carry')  // 落定后确实判死
    w.unmount()
  })

  it('saveAsScheme → createRunScheme POST + 重取 listRunSchemes 整表替换', async () => {
    const created: SchemeV2 = { ...SCHEME_B, schemeId: 'rs-new', name: '回归集' }
    // 第 1 次是画布顶部调试条的(挂载时取方案表,定当前认定的那一个方案;台账
    // §3.154),第 2 次才是运行弹窗装配的
    vi.mocked(api.listRunSchemes)
      .mockResolvedValueOnce([DEFAULT_SCHEME, SCHEME_B])
      .mockResolvedValueOnce([DEFAULT_SCHEME, SCHEME_B])
      .mockResolvedValueOnce([DEFAULT_SCHEME, SCHEME_B, created])
    vi.mocked(api.createRunScheme).mockResolvedValue(created)
    const w = await mountComposerWithDraft()
    const dlg = await openRunDialog(w)

    await dlg.find('[data-testid="scheme-name-input"]').setValue('回归集')
    await dlg.find('[data-testid="save-as-scheme"]').trigger('click')
    await flushPromises()

    expect(api.createRunScheme).toHaveBeenCalledTimes(1)
    expect(api.createRunScheme).toHaveBeenCalledWith('sc-demo',
      expect.objectContaining({ name: '回归集', dataSetSelection: [] }))
    // 另存成功后重取(整表替换 → RunDialog 收到含新方案的 V2 列表);多出的
    // 一次是顶部调试条挂载时那一次
    expect(api.listRunSchemes).toHaveBeenCalledTimes(3)
    expect(dlg.props('schemes')).toEqual([DEFAULT_SCHEME, SCHEME_B, created])
    w.unmount()
  })

  it('发起请求带方案版本对(与预检同一个值);被后端判版本冲突时错误码交给弹窗、弹窗不关', async () => {
    const { ApiError } = await import('@/api/httpError')
    // 默认方案带版本(自建方案在本文件的夹具里引用了不存在数据集,运行键会禁用)
    vi.spyOn(api, 'listRunSchemes').mockResolvedValue([
      { ...DEFAULT_SCHEME, revision: 2, schemeUid: 'u-dft' }, SCHEME_B])
    const precheckRun = vi.spyOn(api, 'precheckRun').mockResolvedValue([PRECHECK_PASS])
    const runScenario = vi.spyOn(api, 'runScenario')
      .mockRejectedValueOnce(new ApiError(409, 'scheme_revision_conflict', '方案已发生变化'))
    const w = await mountComposerWithDraft()
    const dlg = await openRunDialog(w)
    await flushPromises()
    expect(precheckRun.mock.calls.some(([items]) => items[0]?.expectedRevision === 2
      && items[0]?.expectedSchemeUid === 'u-dft')).toBe(true)
    await dlg.find('[data-testid="run-confirm"]').trigger('click')
    await flushPromises()
    expect(runScenario).toHaveBeenCalledTimes(1)
    expect(runScenario.mock.calls[0][0]).toMatchObject({ schemeId: 'rs-dft', expectedRevision: 2, expectedSchemeUid: 'u-dft' })
    // 被拒:弹窗留着,错误码交给弹窗(面板据此重算预检、出「刷新方案」)
    expect(w.findComponent({ name: 'RunDialog' }).exists()).toBe(true)
    expect(w.findComponent({ name: 'RunDialog' }).props('lastRunErrorCode')).toBe('scheme_revision_conflict')
    w.unmount()
  })

  it('被后端判 409 precheck_input_changed(改造计划 S08):错误码交给弹窗、面板按最新入参重检、弹窗不关,不说成「运行失败」', async () => {
    const { ApiError } = await import('@/api/httpError')
    const { toast } = await import('@/utils/toast')
    const errSpy = vi.spyOn(toast, 'error').mockImplementation(() => 0)
    const infoSpy = vi.spyOn(toast, 'info').mockImplementation(() => 0)
    vi.spyOn(api, 'listRunSchemes').mockResolvedValue([
      { ...DEFAULT_SCHEME, revision: 2, schemeUid: 'u-dft' }, SCHEME_B])
    const precheckRun = vi.spyOn(api, 'precheckRun').mockResolvedValue([PRECHECK_PASS])
    vi.spyOn(api, 'runScenario')
      .mockRejectedValueOnce(new ApiError(409, 'precheck_input_changed', '预检之后输入有变化'))
    const w = await mountComposerWithDraft()
    const dlg = await openRunDialog(w)
    await flushPromises()
    const before = precheckRun.mock.calls.length
    await dlg.find('[data-testid="run-confirm"]').trigger('click')
    await flushPromises()
    expect(w.findComponent({ name: 'RunDialog' }).exists()).toBe(true)
    expect(w.findComponent({ name: 'RunDialog' }).props('lastRunErrorCode')).toBe('precheck_input_changed')
    // 面板按当前入参重检(恰好一次由 RunConfigPanel 自己的用例钉;这里弹窗壳重渲可能再多一次)
    expect(precheckRun.mock.calls.length).toBeGreaterThan(before)
    expect(dlg.find('[data-testid="run-input-changed"]').exists()).toBe(true)
    expect(errSpy).not.toHaveBeenCalled()
    expect(infoSpy).toHaveBeenCalledTimes(1)
    errSpy.mockRestore(); infoSpy.mockRestore()
    w.unmount()
  })

  it('深链 ?runScheme=rs-002 → 自动打开运行弹窗并预选该方案,query 即清', async () => {
    mockRoute.query = { runScheme: 'rs-002' }
    vi.spyOn(api, 'getScenario').mockResolvedValue(sampleScenario())
    // 深链块在 loadScenario 完成后执行 — draft 必须落定(真实 axios 会挂起
    // 整个 onMounted 链,深链永不触发)。
    vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({
      assertion_registry: { entries: [] },
    } as any)
    const w = mountPage()
    await flushPromises()

    const dlg = w.findComponent({ name: 'RunDialog' })
    expect(dlg.exists()).toBe(true)                          // 深链自动开窗(无需点「运行」)
    expect(dlg.props('initialSchemeId')).toBe('rs-002')      // 预选传入
    // schemes 到达后 watch 重跑 → 预选落位(非默认 chip active)
    expect(dlg.find('[data-testid="scheme-chip-rs-002"]').classes()).toContain('active')
    // 读取后清 query(防刷新重复弹)
    expect(routerMock.replace).toHaveBeenCalledWith(expect.objectContaining({
      query: expect.objectContaining({ runScheme: undefined }),
    }))
    w.unmount()
  })

  it('深链 ?run=1(场景详情页「配置运行…」)→ 到了就打开运行弹窗、不预选方案,query 即清', async () => {
    mockRoute.query = { run: '1' }
    vi.spyOn(api, 'getScenario').mockResolvedValue(sampleScenario())
    vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({
      assertion_registry: { entries: [] },
    } as any)
    const w = mountPage()
    await flushPromises()

    const dlg = w.findComponent({ name: 'RunDialog' })
    expect(dlg.exists()).toBe(true)                          // 直达运行配置,不用再找「运行」
    expect(dlg.props('initialSchemeId')).toBeNull()          // 不替用户选方案
    expect(routerMock.replace).toHaveBeenCalledWith(expect.objectContaining({
      query: expect.objectContaining({ run: undefined }),   // 防刷新重复弹
    }))
    w.unmount()
  })

  it('深链 ?runScheme=rs-002&runCred=project(方案卡快捷运行转弹窗)→ 预选方案、凭证来源起初是项目凭证,预检按它判;query 即清', async () => {
    mockRoute.query = { runScheme: 'rs-002', runCred: 'project' }
    vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({
      assertion_registry: { entries: [] },
    } as any)
    const precheckRun = vi.spyOn(api, 'precheckRun').mockResolvedValue([PRECHECK_PASS])
    const w = mountProjectPage()
    await flushPromises()

    const dlg = w.findComponent({ name: 'RunDialog' })
    expect(dlg.props('initialSchemeId')).toBe('rs-002')
    expect(dlg.props('initialCredentialSource')).toBe('project')
    // 面板起初选「项目凭证」:用户在快捷运行的小弹层里选了它,转过来不静默换回个人
    expect((dlg.find('[data-testid="credential-source"]').element as HTMLSelectElement).value)
      .toBe('project')
    // 顶部调试条(画布的调试条件)也按自己的条件预检 —— 这里只看弹窗那一份
    // (深链选的方案 rs-002)
    const dialogItems = precheckRun.mock.calls
      .map(([items]) => items[0]).filter((i) => i?.schemeId === 'rs-002')
    expect(dialogItems.some((i) => i.credentialSource === 'project')).toBe(true)
    expect(dialogItems.some((i) => i.credentialSource === 'personal')).toBe(false)
    expect(routerMock.replace).toHaveBeenCalledWith(expect.objectContaining({
      query: expect.objectContaining({ runScheme: undefined, runCred: undefined }),
    }))
    w.unmount()
  })

  it('调试条件(第三步第三片 · 画布):顶部那一条在、画布拿到同一份;点「运行」时它当「仅这次提交」的初值带进弹窗', async () => {
    const w = mountProjectPage()
    await flushPromises()
    expect(w.find('[data-testid="composer-debug-bar"]').exists()).toBe(true)
    ;(w.vm as unknown as { stepIdx: number }).stepIdx = 3      // 步骤编辑:画布在
    await flushPromises()
    const debug = w.findComponent({ name: 'CaseComposerCanvas' }).props('debug') as {
      conditions: { execChoice: string; credentialSource: string }
      setOverride: (key: string, service: string, identity: string) => void
    } | null
    expect(debug).not.toBeNull()
    // 在画布里做了调试期的调整、选了一套执行配置
    debug!.conditions.execChoice = '5'
    debug!.setOverride('maker', 'fin-service', 'qa-temp')
    const dlg = await openRunDialog(w)
    expect(dlg.props('initialExecChoice')).toBe('5')
    expect(dlg.props('initialParticipantOverrides')).toEqual([
      { key: 'maker', service: 'fin-service', identity: 'qa-temp' }])
    expect(dlg.props('initialCredentialSource')).toBe('personal')
    w.unmount()
  })

  it('没有 runScheme 时单带 runCred 不预选凭证来源(缺省个人凭证)', async () => {
    mockRoute.query = { run: '1', runCred: 'project' }
    vi.spyOn(api, 'precheckRun').mockResolvedValue([PRECHECK_PASS])
    const w = mountProjectPage()
    await flushPromises()
    const dlg = w.findComponent({ name: 'RunDialog' })
    // 深链没带方案 = 不预选;初值继承画布顶部的调试条件(个人池,与缺省同义)
    expect(dlg.props('initialCredentialSource')).toBe('personal')
    expect((dlg.find('[data-testid="credential-source"]').element as HTMLSelectElement).value)
      .toBe('personal')
    w.unmount()
  })
})

describe('CaseComposer — 调试与本次提交隔离(改造计划 S09;收敛稿 §2.3;台账 §3.200)', () => {
  it('运行窗口明确列出带入项;窗口里全部恢复不改画布那一份;关掉(取消)再开仍按画布那一份重新带入', async () => {
    const LABEL = 'p-maker-fin-service'
    const sc = sampleScenario()
    sc.config = { participants: [{ key: 'maker', display: '制单人', services: { 'fin-service': LABEL } }] } as never
    vi.spyOn(api, 'getScenario').mockResolvedValue(sc)
    vi.spyOn(api, 'precheckRun').mockResolvedValue([PRECHECK_PASS])
    // 生效预览:这一格映射到 qa-maker;带了临时调整就按调整解析(与后端同一条规则)
    vi.spyOn(runsApi, 'previewEffectiveConfig').mockImplementation(async (body: PreviewRequest) => {
      const over = body.participantOverrides?.[0]
      return {
        env: null, services: {}, missingAuths: [], carry: {}, carryDefaults: {}, auths: {},
        participants: [{
          key: 'maker', display: '制单人', service: 'fin-service', label: LABEL, steps: [1], hooks: [],
          identity: over ? over.identity : 'qa-maker',
          source: over ? 'request_override' : 'exec_config',
          account: { id: 11, username: 'maker01', envId: 1, isDefault: false },
        }],
      } as unknown as EffectiveConfigPreview
    })
    // (mountProjectPage 会自己再 mock 一次 getScenario,带参与者的场景要在这里给)
    const w = mountPage()
    await flushPromises()
    ;(w.vm as unknown as { stepIdx: number }).stepIdx = 3      // 步骤编辑:画布在
    await flushPromises()
    const debug = w.findComponent({ name: 'CaseComposerCanvas' }).props('debug') as {
      conditions: { overrides: Array<{ key: string; service: string; identity: string }> }
      setOverride: (key: string, service: string, identity: string) => void
    } | null
    expect(debug).not.toBeNull()
    debug!.setOverride('maker', 'fin-service', 'qa-temp')
    const cell = { key: 'maker', service: 'fin-service', identity: 'qa-temp' }

    let dlg = await openRunDialog(w)
    const carried = w.find('[data-testid="run-participant-carried"]')
    expect(carried.exists()).toBe(true)                        // 进入运行窗口明确列出带入项
    expect(carried.text()).toContain('从画布调试条件带入 1 项')
    expect(carried.text()).toContain('maker × fin-service → qa-temp')
    // 窗口里全部恢复:三处不再带;画布那一份没动(隔离)
    await w.find('[data-testid="run-participant-restore-all"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="run-participant-adjust-count"]').exists()).toBe(false)
    expect(debug!.conditions.overrides).toEqual([cell])
    // 关掉(取消)= 这次提交的调整清除;画布那一份照旧
    dlg.vm.$emit('close')
    await flushPromises()
    expect(w.findComponent({ name: 'RunDialog' }).exists()).toBe(false)
    expect(debug!.conditions.overrides).toEqual([cell])
    // 再开:仍按画布那一份重新带入
    dlg = await openRunDialog(w)
    expect(w.find('[data-testid="run-participant-carried"]').text()).toContain('maker × fin-service → qa-temp')
    // 画布里改了那一份之后:再开带入的是新的
    dlg.vm.$emit('close')
    await flushPromises()
    debug!.setOverride('maker', 'fin-service', 'qa-other')
    await openRunDialog(w)
    expect(w.find('[data-testid="run-participant-carried"]').text()).toContain('maker × fin-service → qa-other')
    w.unmount()
  })
})

describe('CaseComposer — 契约降级(阶段二 Task 8 → 阶段③ v2 消费面)', () => {
  afterEach(() => { _resetEndpointFullCacheForTest() })

  it('降级 → 从严判定:只被契约托着的条目进 deadEntryIds(锚定方案判失效)', async () => {
    // 失败也是答案:声明面退回 body 面 ⇒ 此刻 path-unresolvable 即真死,
    // 锚定该条目的自建方案在运行弹层里判「配置已失效 — 不可运行」。
    _resetEndpointFullCacheForTest()
    const sc = sampleScenario()
    sc.steps = [{
      kind: 'step', description: 's',
      call: {
        kind: 'api', service: 'fin-service', method: 'POST', path: '/x',
        headers: {}, view_hints: { endpoint_id: 'ep-cp' },
      },
      request: { kind: 'request', body: {} }, strategy: [],
    }] as Scenario['steps']
    vi.spyOn(api, 'getScenario').mockResolvedValue(sc)
    vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({
      assertion_registry: { entries: [
        { id: 'inj-c', name: '契约依赖',
          path: { stepIndex: 0, source: 'body', jsonpath: '$.carry_x' }, value: 1, asserts: [] }] },
    } as any)
    vi.spyOn(api, 'getFullEndpoint').mockRejectedValue(new Error('plate down'))

    const w = mountPage()
    await flushPromises()
    const dlg = await openRunDialog(w)
    expect(dlg.props('deadEntryIds')).toEqual(['inj-c'])    // 从严判定 ⇒ 锚定方案不可跑
    w.unmount()
  })
})
