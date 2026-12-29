/**
 * useRunAssembly — 执行装配公共体(执行设计 §1.5 收编后的唯一实现)。
 *
 * 原三处副本(RunPanelHost 死代码 / CaseComposer 内联 / SchemeWorkbench 镜像)
 * 收编后钉住:
 * - UA-1 4 路并行取数 + dataSets/registry/schemes 同 tick 落(活方案不闪「已失效」)
 * - UA-2 凭证池/authOptions 派生已随 authz M2a S6 绑定瘦身退役(绑定选注册表
 *   别名,不再选凭证;装配体不取凭证池)— 这里钉住退役面不再暴露
 * - UA-3 serviceRows = 声明 ∪ 引用并集(D3;声明源 = draft definition.config.services)
 * - UA-4 dispatch 段:RunRequest 配方键(dataSetIds 派生 + 权威键 + 溯源恒带,
 *   退役键不出现);batchId 由调用方经 runScenario 层传,不在这里
 * - UA-5 saveAsScheme → POST + 重取整表替换
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { ref } from 'vue'
import * as api from '@/api/scenario-composer'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { Scenario } from '@/types/scenario-composer'
import { useRunAssembly } from '@/composables/useRunAssembly'
import { _resetEndpointFullCacheForTest } from '@/composables/useEndpointFull'

const DEFAULT_SCHEME: SchemeV2 = {
  schemeId: 'rs-dft', name: '默认方案', isDefault: true,
  dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
  options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
}

const DRAFT = {
  definition: {
    kind: 'scenario', scenarioId: 'sc-asm',
    config: { services: { 'svc-decl': 'http://decl' }, users: { shared: {}, builtin: {} } },
    steps: [{ call: { service: 'svc-ref' } }, { call: { service: 'svc-decl' } }],
  },
  orchestration: { steps: [{ name: '下单' }, { name: '查单' }], resourceMeta: {} },
  assertion_registry: { entries: [] },
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.restoreAllMocks()
  _resetEndpointFullCacheForTest()
  vi.spyOn(api, 'getScenario').mockResolvedValue(
    { meta: { scenarioId: 'sc-asm', name: 'asm' }, steps: [], stepCount: 2 } as never)
  vi.spyOn(api, 'getScenarioDraft').mockResolvedValue(DRAFT as never)
  vi.spyOn(api, 'listDataSets').mockResolvedValue(
    [{ datasetId: 'ds-1', scenarioId: 'sc-asm', name: 'A', rowCount: 2, preview: [] }] as never)
  vi.spyOn(api, 'listRunSchemes').mockResolvedValue([DEFAULT_SCHEME] as never)
})
afterEach(() => { _resetEndpointFullCacheForTest() })

async function mountedAssembly() {
  const sid = ref<string | null>('sc-asm')
  const asm = useRunAssembly(sid)
  const ok = await asm.load()
  return { asm, sid, ok }
}

describe('useRunAssembly — 取数与派生(执行设计 §1.5)', () => {
  it('UA-2 凭证池/authOptions 派生已随 M2a S6 绑定瘦身退役:装配体不再暴露', async () => {
    const { asm } = await mountedAssembly()
    // M2a S6 前这里派生「owner 凭证池 ∪ 场景内置 users」供绑定下拉;现在
    // 绑定选注册表别名(RunConfigPanel/SchemeLegacyBindingsSection 自取注册表;P10 前名 SchemeRunConfigSection),
    // 装配体不再取凭证池、不再暴露 authOptions/authAliases
    expect('authOptions' in asm).toBe(false)
    expect('authAliases' in asm).toBe(false)
    expect(asm.loaded.value).toBe(true)
    w_unmount_safe()
  })

  it('UA-3 serviceRows = 声明 ∪ 引用并集;引用未声明 → declaredUrl null', async () => {
    const { asm } = await mountedAssembly()
    expect(asm.serviceRows.value).toEqual([
      { service: 'svc-decl', declaredUrl: 'http://decl' },
      { service: 'svc-ref', declaredUrl: null },
    ])
    expect(asm.stepNames.value).toEqual(['下单', '查单'])
    expect(asm.stepCount.value).toBe(2)
    w_unmount_safe()
  })

  it('UA-1 取数失败 → loaded=false + loadError,不抛出(消费方决定呈现)', async () => {
    vi.spyOn(api, 'listRunSchemes').mockRejectedValue(new Error('boom'))
    const { asm } = await mountedAssembly()
    expect(asm.loaded.value).toBe(false)
    expect(asm.loadError.value).toBe('boom')
    w_unmount_safe()
  })
})

describe('useRunAssembly — dispatch / 另存(§1.5 收编段)', () => {
  it('UA-4 dispatch 组装 RunRequest:dataSetIds 派生 + 溯源恒带 + 缺省键省略', async () => {
    const runScenario = vi.fn().mockResolvedValue({ runId: 'r-1', executionId: 3 })
    vi.spyOn(api, 'runScenario').mockImplementation(runScenario)
    const { asm } = await mountedAssembly()

    await asm.dispatch(
      [{ datasetId: 'ds-1', rowIndexes: [0] }],
      { schemeId: 'rs-dft', schemeName: '默认方案', nRuns: 1, parallel: 1 },
    )
    expect(runScenario).toHaveBeenCalledTimes(1)
    const body = runScenario.mock.calls[0][0]
    expect(body.scenarioId).toBe('sc-asm')
    expect(body.dataSetIds).toEqual(['ds-1'])
    expect(body.dataSetSelection).toEqual([{ datasetId: 'ds-1', rowIndexes: [0] }])
    expect(body.schemeId).toBe('rs-dft')
    expect(body.schemeName).toBe('默认方案')
    // 缺省键不上送;退役键不出现
    expect('stepTo' in body).toBe(false)
    expect('env' in body).toBe(false)
    expect('prefix' in body || 'mergePolicy' in body || 'auths' in body
      || 'injectCredentials' in body).toBe(false)
    // W19:全默认执行参数 → runOptions 键整个省略
    expect('runOptions' in body).toBe(false)
    w_unmount_safe()
  })

  it('UA-4b dispatch 组装 runOptions(W19):UI 平铺名 → 生成物形状,debug 随包', async () => {
    const runScenario = vi.fn().mockResolvedValue({ runId: 'r-2', executionId: 4 })
    vi.spyOn(api, 'runScenario').mockImplementation(runScenario)
    const { asm } = await mountedAssembly()

    await asm.dispatch(
      [],
      { schemeId: 'rs-dft', schemeName: '默认方案', stepTo: 1, nRuns: 3, parallel: 2,
        debug: { pause: 'every_step', breakpoints: ['s1:before'] } },
    )
    const body = runScenario.mock.calls[0][0]
    expect(body.runOptions).toEqual({
      step_to: 1, n_runs: 3, parallel: 2, debug: { pause: 'every_step', breakpoints: ['s1:before'] },
    })
    // 旧平铺键不再上送
    expect('stepTo' in body || 'nRuns' in body || 'parallel' in body || 'debug' in body).toBe(false)
    w_unmount_safe()
  })

  it('UA-4c 方案版本对(第三步第二片):成对上送;只给一样或都不给 = 不带(后端要求成对)', async () => {
    const runScenario = vi.fn().mockResolvedValue({ runId: 'r-3', executionId: 5 })
    vi.spyOn(api, 'runScenario').mockImplementation(runScenario)
    const { asm } = await mountedAssembly()

    await asm.dispatch([], { schemeId: 'rs-1', schemeName: '冒烟', expectedRevision: 3, expectedSchemeUid: 'u-1' })
    expect(runScenario.mock.calls[0][0]).toMatchObject({ expectedRevision: 3, expectedSchemeUid: 'u-1' })

    await asm.dispatch([], { schemeId: 'rs-1', schemeName: '冒烟', expectedRevision: 3 })
    expect('expectedRevision' in runScenario.mock.calls[1][0]).toBe(false)
    expect('expectedSchemeUid' in runScenario.mock.calls[1][0]).toBe(false)

    await asm.dispatch([], { schemeId: 'rs-1', schemeName: '冒烟' })
    expect('expectedRevision' in runScenario.mock.calls[2][0]).toBe(false)
    w_unmount_safe()
  })

  it('UA-4d 请求级的临时调整(第三步第三片,Q05):随载荷上送,拷贝一份;没有 = 不带键', async () => {
    const runScenario = vi.fn().mockResolvedValue({ runId: 'r-4', executionId: 6 })
    vi.spyOn(api, 'runScenario').mockImplementation(runScenario)
    const { asm } = await mountedAssembly()
    const over = [{ key: 'maker', service: 'pay-service', identity: 'qa-temp' }]

    await asm.dispatch([], { schemeId: 'rs-1', schemeName: '冒烟', participantOverrides: over })
    expect(runScenario.mock.calls[0][0].participantOverrides).toEqual(over)
    expect(runScenario.mock.calls[0][0].participantOverrides).not.toBe(over)

    await asm.dispatch([], { schemeId: 'rs-1', schemeName: '冒烟' })
    expect('participantOverrides' in runScenario.mock.calls[1][0]).toBe(false)
    w_unmount_safe()
  })

  it('UA-4e 新版交互契约(改造计划 S05):载荷里的标记与证据两样原样上送;没有 = 不带键(旧客户端形状不变)', async () => {
    const runScenario = vi.fn().mockResolvedValue({ runId: 'r-4e', executionId: 6 })
    vi.spyOn(api, 'runScenario').mockImplementation(runScenario)
    const { asm } = await mountedAssembly()

    await asm.dispatch([], {
      schemeId: 'rs-1', schemeName: '冒烟', execConfigContract: 'v2',
      expectedScenarioRevision: 0, inputCredential: 'a.b',
    })
    expect(runScenario.mock.calls[0][0]).toMatchObject({
      execConfigContract: 'v2', expectedScenarioRevision: 0, inputCredential: 'a.b',
    })

    await asm.dispatch([], { schemeId: 'rs-1', schemeName: '冒烟' })
    const plain = runScenario.mock.calls[1][0] as Record<string, unknown>
    expect('execConfigContract' in plain).toBe(false)
    expect('expectedScenarioRevision' in plain).toBe(false)
    expect('inputCredential' in plain).toBe(false)
    w_unmount_safe()
  })

  it('UA-5 saveAsScheme → POST createRunScheme + 重取整表替换', async () => {
    const created: SchemeV2 = { ...DEFAULT_SCHEME, schemeId: 'rs-new', name: '回归', isDefault: false }
    vi.mocked(api.listRunSchemes)
      .mockResolvedValueOnce([DEFAULT_SCHEME])
      .mockResolvedValueOnce([DEFAULT_SCHEME, created])
    vi.spyOn(api, 'createRunScheme').mockResolvedValue(created)
    const { asm } = await mountedAssembly()

    await asm.saveAsScheme({
      name: '回归', dataSetSelection: [], injectionEntryIds: [],
      serviceBindings: {}, options: { step_from: null, step_to: null, n_runs: 2, parallel: 1, subscribe: null },
    })
    expect(api.createRunScheme).toHaveBeenCalledWith('sc-asm', expect.objectContaining({ name: '回归' }))
    expect(api.listRunSchemes).toHaveBeenCalledTimes(2)
    expect(asm.schemes.value.map((s) => s.schemeId)).toEqual(['rs-dft', 'rs-new'])
    w_unmount_safe()
  })
})

/** 组合式无宿主组件;断言后让事件循环走完即可(keep 本文件无悬挂定时器)。 */
function w_unmount_safe() { /* no-op */ }

type ScenarioLike = { meta: { scenarioId: string; name: string }; stepCount: number }
/** 挂起的取数 Promise 的放手函数(类型跟 api.getScenario 的返回对齐) */
type ResolveScenario = (v: Scenario) => void

describe('useRunAssembly — 装配的过期保护(2026-12-15 第二轮评审 P2-01)', () => {
  // 执行器里装配体跟着选中条走:快速 A → B 时两次 load 并发,此前谁后落定
  // 谁覆盖 —— A 晚到就把 B 的右栏渲染成 A 的场景 / 方案。
  function scenarioOf(id: string): Scenario {
    return { meta: { scenarioId: id, name: id.toUpperCase() }, stepCount: 1 } as never
  }

  it('UA-6 先发后至:切到别的场景后,旧场景晚到的结果作废,状态留在新场景', async () => {
    const sid = ref<string | null>('sc-a')
    const asm = useRunAssembly(sid)
    let resolveA!: ResolveScenario
    vi.spyOn(api, 'getScenario')
      .mockImplementationOnce(() => new Promise<Scenario>((r) => { resolveA = r }))
      .mockResolvedValueOnce(scenarioOf('sc-b'))
    const loadingA = asm.load()                       // A:悬着
    expect(asm.loading.value).toBe(true)

    sid.value = 'sc-b'                                 // 用户切到 B
    expect(await asm.load()).toBe(true)                // B:先落定
    expect((asm.scenario.value as unknown as ScenarioLike).meta.scenarioId).toBe('sc-b')

    resolveA(scenarioOf('sc-a'))                       // A:此刻才回来
    expect(await loadingA).toBe(false)                 // 那一次作废
    expect((asm.scenario.value as unknown as ScenarioLike).meta.scenarioId).toBe('sc-b')
    expect(asm.loading.value).toBe(false)
    w_unmount_safe()
  })

  it('UA-6b 晚到的是旧场景的失败:不把错误面写给新场景', async () => {
    const sid = ref<string | null>('sc-a')
    const asm = useRunAssembly(sid)
    let rejectA!: (e: Error) => void
    vi.spyOn(api, 'getScenario')
      .mockImplementationOnce(() => new Promise((_, r) => { rejectA = r }))
      .mockResolvedValueOnce(scenarioOf('sc-b') as never)
    const loadingA = asm.load()

    sid.value = 'sc-b'
    expect(await asm.load()).toBe(true)

    rejectA(new Error('boom-a'))
    expect(await loadingA).toBe(false)
    expect(asm.loadError.value).toBeNull()
    expect(asm.loaded.value).toBe(true)
    w_unmount_safe()
  })

  it('UA-6c 最新的一次失败照常落错误面(过期保护不吞当前场景的错)', async () => {
    const sid = ref<string | null>('sc-a')
    const asm = useRunAssembly(sid)
    let resolveA!: ResolveScenario
    vi.spyOn(api, 'getScenario')
      .mockImplementationOnce(() => new Promise<Scenario>((r) => { resolveA = r }))
      .mockRejectedValueOnce(new Error('boom-b'))
    const loadingA = asm.load()

    sid.value = 'sc-b'
    expect(await asm.load()).toBe(false)
    resolveA(scenarioOf('sc-a'))
    expect(await loadingA).toBe(false)

    expect(asm.loadError.value).toBe('boom-b')
    expect(asm.loading.value).toBe(false)
    w_unmount_safe()
  })

  // ── 2026-12-16 第三份评审 P1-02:快速 A → B → A ──────────────
  // 上面的序号只认「最新一次 load」。切回已经装配过的 A 时宿主不再发
  // load(没有新序号),在途的 B 就成了最新 —— 它落地照常写状态,选中的是
  // A、装配体里却是 B。两条:宿主一切换就作废在途的(invalidate);落地时
  // 除了序号还比对「场景号还是不是发起时的那个」。

  it('UA-7 invalidate 作废在途的那次:晚到不写状态,loading 与错误面立即回落', async () => {
    const sid = ref<string | null>('sc-a')
    const asm = useRunAssembly(sid)
    vi.spyOn(api, 'getScenario').mockResolvedValueOnce(scenarioOf('sc-a') as never)
    expect(await asm.load()).toBe(true)                 // A 装配完成

    let resolveB!: ResolveScenario
    vi.spyOn(api, 'getScenario')
      .mockImplementationOnce(() => new Promise<Scenario>((r) => { resolveB = r }))
    sid.value = 'sc-b'
    const loadingB = asm.load()                         // B:悬着
    expect(asm.loading.value).toBe(true)

    sid.value = 'sc-a'                                  // B 没回来就切回 A
    expect(asm.loading.value).toBe(true)                // 还在途上(宿主此刻画「取数中」)

    asm.invalidate()                                    // 宿主:装配体里已是 A,作废在途的 B
    expect(asm.loading.value).toBe(false)
    expect(asm.loadError.value).toBeNull()

    resolveB(scenarioOf('sc-b'))                        // B 此刻才到
    expect(await loadingB).toBe(false)                  // 作废
    expect((asm.scenario.value as unknown as ScenarioLike).meta.scenarioId).toBe('sc-a')
    expect(asm.loading.value).toBe(false)
    w_unmount_safe()
  })

  it('UA-7b 宿主没作废时:晚到结果按「场景号已不是发起时的那个」丢弃(成功、失败两支)', async () => {
    const sid = ref<string | null>('sc-b')
    const asm = useRunAssembly(sid)
    let resolveB!: ResolveScenario
    vi.spyOn(api, 'getScenario')
      .mockImplementationOnce(() => new Promise<Scenario>((r) => { resolveB = r }))
    const loadingB = asm.load()                         // B:悬着
    sid.value = 'sc-a'                                  // 切走:没有新的 load,也没人作废
    resolveB(scenarioOf('sc-b'))                        // B 此刻才到
    expect(await loadingB).toBe(false)
    expect(asm.scenario.value).toBeNull()               // 没有把 B 的数据写进来
    expect(asm.loading.value).toBe(false)

    let rejectB!: (e: Error) => void
    vi.spyOn(api, 'getScenario')
      .mockImplementationOnce(() => new Promise((_, r) => { rejectB = r }))
    sid.value = 'sc-b'
    const loadingB2 = asm.load()
    sid.value = 'sc-a'
    rejectB(new Error('boom-b'))
    expect(await loadingB2).toBe(false)
    expect(asm.loadError.value).toBeNull()              // 失败那一支同理
    expect(asm.loading.value).toBe(false)
    w_unmount_safe()
  })

  it('UA-7c 作废不依赖场景号:同一个场景内在途的那次,invalidate 之后落地也不写状态', async () => {
    // 上面两条里「序号」与「场景号」两道闸互相冗余(去掉任一,用例仍绿)。
    // 序号这一道单独的职责:作废与场景切换无关 —— 宿主说作废就是作废
    const sid = ref<string | null>('sc-a')
    const asm = useRunAssembly(sid)
    let resolveA!: ResolveScenario
    vi.spyOn(api, 'getScenario')
      .mockImplementationOnce(() => new Promise<Scenario>((r) => { resolveA = r }))
    const loadingA = asm.load()
    expect(asm.loading.value).toBe(true)

    sid.value = null                                      // 没有选中任何场景
    asm.invalidate()
    sid.value = 'sc-a'                                    // 又选回来:场景号与在途的相同
    expect(asm.loading.value).toBe(false)

    resolveA(scenarioOf('sc-a'))                          // 在途的那次此刻才到
    expect(await loadingA).toBe(false)                    // 仍按序号作废
    expect(asm.scenario.value).toBeNull()
    expect(asm.loaded.value).toBe(false)
    expect(asm.loading.value).toBe(false)
    w_unmount_safe()
  })
})
