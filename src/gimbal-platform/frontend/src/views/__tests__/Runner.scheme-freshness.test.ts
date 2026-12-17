/**
 * Runner × RunConfigPanel 真实组件联动 —— 方案在别处被改过之后,执行器
 * 「看到的 = 会发出的」。
 *
 * 2026-12-16 第三份外部评审第二节 P1-01(台账 §3.103 ①):执行器手里有两份
 * 方案数据 —— 入队那一份(队列条的快照,卡片下拉 / 预检 / 发起读它)与每次
 * 选中时装配体重新取的那一份(右栏读它)。场景 A 入队后方案在别的页面被改
 * (方案工作台、同事改共享的项目场景、组合重绑、方案被删),切回 A:右栏
 * 显示新配置,发起的是旧配置,界面没有任何提示。
 *
 * 修法(用户 2026-12-16 定:默认提示,不自动跟随):右栏改读条上的方案;
 * 装配重取后与条上的快照比对,不同就在卡片上提示并给「刷新方案」键;
 * 刷新 = 换掉条上的方案、保留执行级的凭证来源、作废方案级配置、重跑预检。
 *
 * 与 Runner.queue-state 同款:不桩 RunConfigPanel。`server.schemes` 是
 * 「服务端的方案」:入队快照与装配体都从它取,用例在两步之间改它来模拟
 * 别处的修改。
 *
 * 2026-12-16 第五份外部评审(台账 §3.106):「方案在别处改过」在发起这一步
 * 改由后端判定 —— 预检与发起都带条上快照的版本(expectedRevision),对不上
 * 就拒绝(409 scheme_revision_conflict;方案已不在 422 scheme_not_owned)。
 * 此前是启动前逐条重取比对(N 条多 N 次串行请求)。这里的 runScenario /
 * precheckRun 桩照后端的行为写(serverSchemeOf / versionMismatch),与
 * tests/test_scheme_revision_check.py 同款。
 *
 * 2026-12-17 第六份外部评审(台账 §3.107):版本 = 实体 + 修订(方案编号删了
 * 会被复用、修订从 1 起,只比修订拦不住「删除后同号同版重建」),预检与发起
 * 成对带 expectedRevision / expectedSchemeUid,快照缺任一样都不带;被后端
 * 判对不上的那一刻旧的预检结论就作废(P2-02),重取不到最新方案也有恢复
 * 入口「重新获取方案」(P2-01)。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Ref } from 'vue'
import Runner from '@/views/Runner.vue'
import { listRunSchemes, precheckRun, runScenario } from '@/api/scenario-composer'
import type { PrecheckItem, PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import { previewEffectiveConfig } from '@/api/runs'
import { ApiError } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { toast } from '@/utils/toast'

/** 「服务端的方案」:按场景号存;用例在两步之间改它来模拟别处的修改。
 *  down = 方案接口不通(重取失败)—— 每条用例开头复位,不会跨用例残留 */
const server = vi.hoisted(() => ({
  schemes: {} as Record<string, SchemeV2[]>,
  down: false,
}))

vi.mock('@/api/scenario-composer', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/scenario-composer')>()
  return {
    ...orig,
    listScenarioOptions: vi.fn().mockResolvedValue({
      items: [
        { scenarioId: 'sc-1', name: '场景一', visibility: 'private' },
        { scenarioId: 'sc-2', name: '场景二', visibility: 'private' },
      ],
      total: 2,
    }),
    listRunSchemes: vi.fn(async (sid: string) => {
      if (server.down) throw new Error('network down')
      return JSON.parse(JSON.stringify(server.schemes[sid] ?? [])) as SchemeV2[]
    }),
    precheckRun: vi.fn(),
    runScenario: vi.fn().mockResolvedValue({ runId: 'r', executionId: 1 }),
  }
})

vi.mock('@/api/runs', async (importOriginal) => {
  // 生效预览的请求桩(其余导出用原模块的)
  const orig = await importOriginal<typeof import('@/api/runs')>()
  return { ...orig, previewEffectiveConfig: vi.fn() }
})

vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: vi.fn().mockResolvedValue([]),
}))

const ALIASES = vi.hoisted(() => ['t24-a', 't24-b'].map((aliasName) => ({
  aliasName, baseService: 'svc-a', slot: aliasName, kind: 'plate', envId: 1,
  refMode: 'username', refUsername: `${aliasName}-u`, display: '',
  createdAt: '', updatedAt: '',
})))

vi.mock('@/api/service-aliases', () => ({
  listAllAliases: vi.fn().mockResolvedValue(ALIASES),
}))

vi.mock('@/api/environments', () => ({
  listEnvironments: vi.fn().mockResolvedValue([{ id: 1, name: 'SIT' }]),
}))

vi.mock('@/composables/useRunAssembly', async (importOriginal) => {
  // 只桩装配体本身;buildRunRequest(发起请求的拼装)用原模块的
  const orig = await importOriginal<typeof import('@/composables/useRunAssembly')>()
  const { ref } = await import('vue')
  return {
    ...orig,
    useRunAssembly: (sid: Ref<string | null>) => {
      const scenario = ref<Record<string, unknown> | null>(null)
      const schemes = ref<SchemeV2[]>([])
      const loading = ref(false)
      const loadError = ref('')
      let gen = 0
      const invalidate = vi.fn(() => { gen += 1 })
      const load = vi.fn(async (): Promise<boolean> => {
        const mine = gen
        const want = sid.value ?? ''
        loading.value = true
        await Promise.resolve()
        if (mine !== gen) return false
        scenario.value = { meta: { scenarioId: want, name: '场景' }, projectId: 7, stepCount: 2 }
        // 每次装配都重新取:拿到的是「服务端」此刻的方案
        schemes.value = JSON.parse(JSON.stringify(server.schemes[want] ?? [])) as SchemeV2[]
        loading.value = false
        return true
      })
      return {
        load, invalidate, loading, loadError, scenario, schemes,
        dataSets: ref([]), registry: ref({ entries: [] }),
        serviceRows: ref([{ service: 'svc-a', declaredUrl: null }]),
        stepNames: ref(['登录', '下单']), surface: { deadIds: ref([]) },
      }
    },
  }
})

/** 方案读面:实体(schemeUid,库生成、删除重建必不同)+ 修订;用例可以
 *  用 schemeUid: undefined 模拟旧后端的读面(没有实体) */
function scheme(over: Partial<SchemeV2>): SchemeV2 {
  return {
    schemeId: 'default', name: '默认', isDefault: true, revision: 3,
    schemeUid: `uid-${over.schemeId ?? 'default'}`,
    dataSetSelection: [], injectionEntryIds: [], serviceBindings: {}, options: {},
    ...over,
  }
}

const DEFAULT_A = (): SchemeV2 => scheme({
  serviceBindings: { 'svc-a': { alias: 't24-a' } },
})
const CUSTOM = (): SchemeV2 => scheme({
  schemeId: 's-custom', name: '仓管员视角', isDefault: false, revision: 2,
  dataSetSelection: [{ datasetId: 'ds-9' }], options: { n_runs: 2, parallel: 3 },
})

function pc(schemeId: string): PrecheckResult {
  return {
    scenarioId: 'sc-1', schemeId, found: true, schemeFound: true, schemeValid: true,
    deadDatasetIds: [], danglingEntryIds: [], unboundServices: [],
    builtinAuthShadowed: [],
  }
}

function mountRunner(withPreview = false) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { template: '<div/>' } },
      { path: '/executions', component: { template: '<div/>' } }],
  })
  return mount(Runner, {
    global: {
      plugins: [router],
      // 生效预览的弹层缺省桩掉;要测它判版本冲突那条链的用例传真弹层
      stubs: { EffectivePreviewDialog: !withPreview, QTip: true },
    },
  })
}

async function settled(): Promise<void> {
  for (let i = 0; i < 4; i++) await flushPromises()
}

/** 服务端:两个场景各一份默认方案(A 的默认方案绑 t24-a) */
function seedServer(): void {
  server.down = false
  server.schemes = {
    'sc-1': [DEFAULT_A()],
    'sc-2': [scheme({ serviceBindings: {} })],
  }
}

// ── 后端的行为(与 app/routers/runs.py、run_dispatcher.py、run_precheck.py 同款)──
function serverSchemeOf(it: { scenarioId: string; schemeId?: string }): SchemeV2 | undefined {
  return (server.schemes[it.scenarioId] ?? []).find((s) => s.schemeId === it.schemeId)
}

type Seen = { scenarioId: string; schemeId?: string; expectedRevision?: number; expectedSchemeUid?: string }

/** 请求带的「实体 + 修订」与服务端当前的方案对不上(两样都带了才比:旧
 *  客户端不带 = 不校验;只带一样后端 422,前端拼不出来)。实体不同 = 删除后
 *  在同一个编号上重建(修订可能相同) */
function versionMismatch(it: Seen): boolean {
  const cur = serverSchemeOf(it)
  return !!cur && it.expectedRevision != null && it.expectedSchemeUid != null
    && (it.expectedRevision !== cur.revision || it.expectedSchemeUid !== cur.schemeUid)
}

function conflictError(it: Seen): ApiError {
  const cur = serverSchemeOf(it)
  const recreated = it.expectedSchemeUid !== cur?.schemeUid
  return new ApiError(409, 'scheme_revision_conflict', recreated
    ? `方案 ${it.schemeId} 已被删除后重建(不是你看到的那个方案):刷新方案后重新发起`
    : `方案 ${it.schemeId} 在别处改过(你看到的是第 ${it.expectedRevision} 版,现在是第 ${cur?.revision} 版):刷新方案后重新发起`,
    { expectedRevision: it.expectedRevision, currentRevision: cur?.revision,
      ...(recreated ? { schemeRecreated: true } : {}) })
}

/** 发起:路由层查过方案在、派发段读之前被删 → 404 run_scheme_not_found
 *  (2026-12-17 起不回落默认方案);更早被查出来 → 422 scheme_not_owned;
 *  待修复闸先于版本核对 → 409 scheme_repair_required;版本对不上 → 409 */
function serveRunScenario(): void {
  vi.mocked(runScenario).mockImplementation(async (req) => {
    const cur = serverSchemeOf(req)
    if (!cur) {
      throw new ApiError(422, 'scheme_not_owned', `执行方案不存在或不属于该场景: ${req.schemeId}`)
    }
    if (cur.repairStatus === 'blocked') {
      throw new ApiError(409, 'scheme_repair_required',
        '运行方案处于待修复状态(组合依赖受阻),请先在方案修复入口完成修复后再执行(§20.3)')
    }
    if (versionMismatch(req)) throw conflictError(req)
    return { runId: 'r', executionId: 1 }
  })
}

/** 预检:待修复 → repairBlocked;版本对不上 → 这条不可跑,contextError 同码
 *  并带两边的版本号 */
function servePrecheck(): void {
  vi.mocked(precheckRun).mockImplementation(async ([it]) => {
    const base = pc(it?.schemeId ?? 'default')
    const cur = it ? serverSchemeOf(it) : undefined
    if (it && !cur) return [{ ...base, schemeFound: false, schemeValid: false }]
    if (cur?.repairStatus === 'blocked') {
      return [{
        ...base, schemeValid: false, repairBlocked: true,
        repairReason: '绑定的账户组合已不存在', repairRevision: cur.revision,
      }]
    }
    if (it && versionMismatch(it)) {
      const err = conflictError(it)
      return [{
        ...base, schemeValid: false,
        contextError: {
          code: 'scheme_revision_conflict', message: err.message,
          expectedRevision: it.expectedRevision, currentRevision: serverSchemeOf(it)?.revision,
          ...('schemeRecreated' in err.detail! ? { schemeRecreated: true } : {}),
        },
      }]
    }
    return [base]
  })
}

async function mountAndQueueA() {
  servePrecheck()
  const w = mountRunner()
  await settled()
  await w.get('[data-testid="runner-open-picker"]').trigger('click')
  await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
  await settled()
  return w
}

/** 「在别处改方案」= 切到场景 B(装配体去取 B),改服务端,再点回 A(装配体重取 A) */
async function changeElsewhere(w: ReturnType<typeof mountRunner>, mutate: () => void) {
  await w.get('[data-testid="runner-add-btn-sc-2"]').trigger('click')
  await settled()
  mutate()
  await w.get('[data-testid="queue-item-0"]').trigger('click')
  await settled()
}

const val = (w: ReturnType<typeof mountRunner>, sel: string): string =>
  (w.get(sel).element as HTMLInputElement | HTMLSelectElement).value

/** 这个场景的发起请求(队列里不止一条时,别的场景也在发) */
function runsFor(sid: string): Record<string, unknown>[] {
  return vi.mocked(runScenario).mock.calls
    .map((c) => c[0] as unknown as Record<string, unknown>)
    .filter((r) => r.scenarioId === sid)
}

/** 这个场景最近一次的发起请求(队列里不止一条时,最后一次调用是别的场景的) */
function lastRunFor(sid: string): Record<string, unknown> {
  const calls = vi.mocked(runScenario).mock.calls
    .map((c) => c[0] as unknown as Record<string, unknown>)
  return calls.filter((r) => r.scenarioId === sid).at(-1)!
}

describe('Runner × RunConfigPanel:方案在别处被改过(台账 §3.103 ①)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    useAuthStore().projects = [
      { id: 7, name: '示例项目', kind: 'normal', role: 'member' },
    ] as never
    vi.clearAllMocks()
    seedServer()
    serveRunScenario()
  })

  it('切回后右栏显示的 = 条上的快照;卡片提示方案有更新;不刷新就启动会被后端拒绝', async () => {
    const w = await mountAndQueueA()
    expect(val(w, '[data-testid="binding-alias"]')).toBe('t24-a')

    await changeElsewhere(w, () => {
      server.schemes['sc-1'] = [scheme({
        revision: 4, serviceBindings: { 'svc-a': { alias: 't24-b' } },
      })]
    })

    // 右栏读条上的方案:看到的还是入队时的 t24-a(不是装配体重取到的 t24-b)
    expect(val(w, '[data-testid="binding-alias"]')).toBe('t24-a')
    const hint = w.find('[data-testid="scheme-stale-0"]')
    expect(hint.exists()).toBe(true)
    expect(hint.text()).toContain('别处')

    // 不刷新就点启动:请求带着快照的版本(第 3 版),后端对不上拒绝这一条
    // (第五份评审:判定在后端,此前是发起前逐条重取比对);场景二没被改过,
    // 照常发起;A 留在队列第一条
    vi.spyOn(toast, 'warning').mockImplementation(() => 0)   // toast.warning 返回吐司 id(number)
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    const calls = vi.mocked(runScenario).mock.calls.map(([r]) => r)
    expect(calls.map((r) => r.scenarioId)).toEqual(['sc-1', 'sc-2'])
    expect(calls[0]!.expectedRevision).toBe(3)
    expect(w.get('[data-testid="queue-item-0"]').text()).toContain('sc-1')
    expect(w.findAll('[data-testid^="queue-item-"]')).toHaveLength(1)
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    w.unmount()
  })

  it('点「刷新方案」:换条上的方案、重跑预检、发起用新配置;提示撤掉', async () => {
    const w = await mountAndQueueA()
    await changeElsewhere(w, () => {
      server.schemes['sc-1'] = [scheme({
        revision: 4, serviceBindings: { 'svc-a': { alias: 't24-b' } },
      })]
    })
    const before = vi.mocked(precheckRun).mock.calls.length

    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    expect(val(w, '[data-testid="binding-alias"]')).toBe('t24-b')
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(false)
    // 刷新后按新绑定重跑了一次预检
    expect(vi.mocked(precheckRun).mock.calls.length).toBe(before + 1)
    const lastPrecheck = vi.mocked(precheckRun).mock.calls.at(-1)?.[0][0] as PrecheckItem
    expect(lastPrecheck.serviceBindings).toEqual({ 'svc-a': { alias: 't24-b' } })

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRunFor('sc-1').serviceBindings).toEqual({ 'svc-a': { alias: 't24-b' } })
    w.unmount()
  })

  it('刷新保留执行级的凭证来源,作废方案级配置(回到新方案的原值)', async () => {
    const w = await mountAndQueueA()
    await w.get('[data-testid="credential-source"]').setValue('project')
    await w.get('[data-testid="n-runs"]').setValue(3)
    await settled()
    expect(w.get('[data-testid="queue-item-0"]').text()).toContain('已定制')

    await changeElsewhere(w, () => {
      server.schemes['sc-1'] = [scheme({
        revision: 5, serviceBindings: { 'svc-a': { alias: 't24-b' } },
        options: { n_runs: 2, parallel: 1 },
      })]
    })
    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    // 凭证来源是执行级的,留着;次数是方案级的,回到新方案原值(2),不是 3
    expect(val(w, '[data-testid="credential-source"]')).toBe('project')
    expect(val(w, '[data-testid="n-runs"]')).toBe('2')
    expect(val(w, '[data-testid="binding-alias"]')).toBe('t24-b')

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRunFor('sc-1').credentialSource).toBe('project')
    expect(lastRunFor('sc-1').runOptions).toEqual({ n_runs: 2 })
    w.unmount()
  })

  it('选的自建方案在别处被删:提示;刷新后回落到默认方案', async () => {
    server.schemes['sc-1'] = [DEFAULT_A(), CUSTOM()]
    const w = await mountAndQueueA()
    await w.get('[data-testid="queue-scheme"]').setValue('s-custom')
    await settled()
    expect(w.find('[data-testid="scheme-summary"]').exists()).toBe(true)

    await changeElsewhere(w, () => {
      server.schemes['sc-1'] = [DEFAULT_A()]       // 自建方案被删
    })
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)

    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    expect(val(w, '[data-testid="queue-scheme"]')).toBe('default')
    expect(w.find('[data-testid="scheme-summary"]').exists()).toBe(false)
    expect(vi.mocked(precheckRun).mock.calls.at(-1)?.[0][0]).toMatchObject({
      scenarioId: 'sc-1', schemeId: 'default',
    })
    w.unmount()
  })

  it('方案没被改过:切走再切回不出提示,也没有刷新键', async () => {
    const w = await mountAndQueueA()
    await changeElsewhere(w, () => { /* 别处没改 */ })
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(false)
    expect(w.find('[data-testid="scheme-refresh-0"]').exists()).toBe(false)
    expect(val(w, '[data-testid="binding-alias"]')).toBe('t24-a')
    w.unmount()
  })

  it('只在名字这类不影响执行的地方变了也算更新(不只比 revision)', async () => {
    const w = await mountAndQueueA()
    await changeElsewhere(w, () => {
      server.schemes['sc-1'] = [scheme({ name: '默认(改了名)', serviceBindings: { 'svc-a': { alias: 't24-a' } } })]
    })
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    w.unmount()
  })

  // 指纹(schemeSig)里逐个字段单独变、其余不变,都要算「改过」—— 钉住字段清单:
  // 少一个字段,那个字段在别处变了就静默不算更新。基底带 A 的默认绑定,每行
  // 只动一个字段(基底不带绑定的话,每一行都是靠「绑定不同」判出来的)
  const BASE_A = (): Partial<SchemeV2> => ({ serviceBindings: { 'svc-a': { alias: 't24-a' } } })
  it.each<[string, Partial<SchemeV2>]>([
    ['schemeId', { schemeId: 'default-2' }],
    ['revision', { revision: 9 }],
    ['name', { name: '默认(改了名)' }],
    ['isDefault', { isDefault: false }],
    ['repairStatus', { repairStatus: 'blocked' }],
    ['accountComboId', { accountComboId: 5 }],
    ['serviceBindings', { serviceBindings: { 'svc-a': { alias: 't24-b' } } }],
    ['dataSetSelection', { dataSetSelection: [{ datasetId: 'ds-9' }] }],
    ['injectionEntryIds', { injectionEntryIds: ['entry-1'] }],
    ['options', { options: { n_runs: 5 } }],
  ])('只改 %s:也算改过', async (_label, patch) => {
    const w = await mountAndQueueA()
    await changeElsewhere(w, () => {
      server.schemes['sc-1'] = [scheme({ ...BASE_A(), ...patch })]
    })
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    w.unmount()
  })

  it('提示在没选中的条上:刷新只动那一条(换方案、留凭证来源、作废方案级配置),右栏不受影响', async () => {
    const w = await mountAndQueueA()
    await w.get('[data-testid="credential-source"]').setValue('project')
    await w.get('[data-testid="n-runs"]').setValue(3)
    await settled()
    await changeElsewhere(w, () => {
      server.schemes['sc-1'] = [scheme({
        revision: 5, serviceBindings: { 'svc-a': { alias: 't24-b' } },
        options: { n_runs: 2, parallel: 1 },
      })]
    })
    // A(index 0)带着提示;选中另一条 —— 右栏是场景二的
    await w.get('[data-testid="queue-item-1"]').trigger('click')
    await settled()
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    expect(val(w, '[data-testid="binding-alias"]')).toBe('')
    expect(val(w, '[data-testid="credential-source"]')).toBe('personal')
    const before = vi.mocked(precheckRun).mock.calls.length

    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(false)
    // 只为 A 重跑了一次预检:新方案的绑定,A 自己的凭证来源,次数是新方案原值
    expect(vi.mocked(precheckRun).mock.calls.length).toBe(before + 1)
    expect(vi.mocked(precheckRun).mock.calls.at(-1)?.[0][0]).toMatchObject({
      scenarioId: 'sc-1', schemeId: 'default', credentialSource: 'project',
      serviceBindings: { 'svc-a': { alias: 't24-b' } },
    })
    // 右栏还是场景二的
    expect(val(w, '[data-testid="binding-alias"]')).toBe('')
    expect(val(w, '[data-testid="credential-source"]')).toBe('personal')

    // 再选中 A:右栏 = 新方案原值 + 项目凭证
    await w.get('[data-testid="queue-item-0"]').trigger('click')
    await settled()
    expect(val(w, '[data-testid="binding-alias"]')).toBe('t24-b')
    expect(val(w, '[data-testid="n-runs"]')).toBe('2')
    expect(val(w, '[data-testid="credential-source"]')).toBe('project')
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRunFor('sc-1').serviceBindings).toEqual({ 'svc-a': { alias: 't24-b' } })
    expect(lastRunFor('sc-1').runOptions).toEqual({ n_runs: 2 })
    expect(lastRunFor('sc-1').credentialSource).toBe('project')
    w.unmount()
  })

  it('没选中的条上,选的自建方案被删:刷新后回落到默认方案,预检按默认方案重跑', async () => {
    server.schemes['sc-1'] = [DEFAULT_A(), CUSTOM()]
    const w = await mountAndQueueA()
    await w.get('[data-testid="queue-scheme"]').setValue('s-custom')
    await settled()
    await changeElsewhere(w, () => {
      server.schemes['sc-1'] = [DEFAULT_A()]       // 自建方案被删
    })
    await w.get('[data-testid="queue-item-1"]').trigger('click')
    await settled()
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)

    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    expect(val(w, '[data-testid="queue-scheme"]')).toBe('default')
    expect(vi.mocked(precheckRun).mock.calls.at(-1)?.[0][0]).toMatchObject({
      scenarioId: 'sc-1', schemeId: 'default',
    })
    w.unmount()
  })

  it('刷新落在选中条上:右栏重新挂载,调试开关这类不跟方案走的本地状态一并清掉', async () => {
    const w = await mountAndQueueA()
    await w.get('[data-testid="debug-enabled"]').setValue(true)
    await settled()
    expect((w.get('[data-testid="debug-enabled"]').element as HTMLInputElement).checked).toBe(true)

    await changeElsewhere(w, () => {
      server.schemes['sc-1'] = [scheme({
        revision: 4, serviceBindings: { 'svc-a': { alias: 't24-b' } },
      })]
    })
    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    const debug = w.get('[data-testid="debug-enabled"]').element as HTMLInputElement
    expect(debug.checked).toBe(false)                 // 不重新挂载的话,它会留着
    expect(val(w, '[data-testid="binding-alias"]')).toBe('t24-b')

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    // 发出去的也只有新方案的绑定,没有调试
    expect(lastRunFor('sc-1').serviceBindings).toEqual({ 'svc-a': { alias: 't24-b' } })
    expect(lastRunFor('sc-1').runOptions).toBeUndefined()
    w.unmount()
  })

  // ── 2026-12-16 第四份评审 ──────────────────────────────────────
  it('P1-01 只改了账户组合、显式绑定没变:刷新后也要重跑预检', async () => {
    const w = await mountAndQueueA()
    await changeElsewhere(w, () => {
      server.schemes['sc-1'] = [scheme({ ...BASE_A(), revision: 4, accountComboId: 7 })]
    })
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    const before = vi.mocked(precheckRun).mock.calls.length

    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    // 预检请求体里没有组合(后端按 schemeId 自己读),入参变了的只有版本号;
    // 结论必须按新方案重算 —— 否则新方案顶着旧方案的预检结论
    expect(vi.mocked(precheckRun).mock.calls.length).toBe(before + 1)
    expect(vi.mocked(precheckRun).mock.calls.at(-1)?.[0][0]).toMatchObject({ expectedRevision: 4 })
    w.unmount()
  })

  // ── 2026-12-16 第四份评审 P2-01;第五份评审改为后端判定 ──────────
  it('入队后被改过的那条:发起被后端拒绝,不发起、留在队列并出提示', async () => {
    const warn = vi.spyOn(toast, 'warning').mockImplementation(() => 0)   // toast.warning 返回吐司 id(number)
    const w = await mountAndQueueA()
    await w.get('[data-testid="n-runs"]').setValue(3)
    await settled()
    // 别处改了 A 的默认方案。队列里只有这一条,没有「切走再切回」,执行器
    // 还不知道 —— 卡片上没有提示
    server.schemes['sc-1'] = [scheme({
      revision: 4, serviceBindings: { 'svc-a': { alias: 't24-b' } },
    })]
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(false)

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    // 请求发过一次,带着快照的版本;后端对不上 → 这条不算发起
    expect(runScenario).toHaveBeenCalledTimes(1)
    expect(lastRunFor('sc-1').expectedRevision).toBe(3)
    expect(w.find('[data-testid="queue-item-0"]').exists()).toBe(true)
    // 被拒之后重取一份挂到条上:提示与刷新键都出来了
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    expect(w.find('[data-testid="scheme-refresh-0"]').exists()).toBe(true)
    // 不自动换成最新的:临时配置原样留着(换不换由用户点「刷新方案」决定)
    expect(val(w, '[data-testid="binding-alias"]')).toBe('t24-a')
    expect(val(w, '[data-testid="n-runs"]')).toBe('3')
    const said = warn.mock.calls.map((c) => (typeof c[0] === 'string' ? c[0] : c[0]?.message)).join('｜')
    expect(said).toContain('方案在别处改过')
    expect(said).toContain('刷新方案')
    expect(said).not.toContain('已发起 0 条')          // 一条都没发,就不摆「发起」的架子
    expect(warn).toHaveBeenCalledTimes(1)

    // 刷新成最新方案再启动:按新方案的绑定发出(刷新清掉方案级配置:3 次回到 1 次)
    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    expect(val(w, '[data-testid="binding-alias"]')).toBe('t24-b')
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRunFor('sc-1').serviceBindings).toEqual({ 'svc-a': { alias: 't24-b' } })
    expect(lastRunFor('sc-1').expectedRevision).toBe(4)
    expect(w.find('[data-testid="queue-item-0"]').exists()).toBe(false)
    w.unmount()
  })

  it('启动不再逐条重取方案:发起前没有多出来的方案请求(第五份评审 P2-01)', async () => {
    const w = await mountAndQueueA()
    await w.get('[data-testid="runner-add-btn-sc-2"]').trigger('click')
    await settled()
    const before = vi.mocked(listRunSchemes).mock.calls.length

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    // 两条都发出去了;方案只在入队与装配时取过
    expect(runScenario).toHaveBeenCalledTimes(2)
    expect(vi.mocked(listRunSchemes).mock.calls.length).toBe(before)
    expect(w.find('[data-testid^="queue-item-"]').exists()).toBe(false)
    w.unmount()
  })

  it('后端的版本核对只拦被改过的那一条;没改过的照常发起', async () => {
    const warn = vi.spyOn(toast, 'warning').mockImplementation(() => 0)   // toast.warning 返回吐司 id(number)
    const w = await mountAndQueueA()
    await w.get('[data-testid="runner-add-btn-sc-2"]').trigger('click')
    await settled()
    server.schemes['sc-2'] = [scheme({ name: '默认(改了名)', revision: 4 })]   // 只有 B 的变了

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    const calls = vi.mocked(runScenario).mock.calls.map(([r]) => r)
    expect(calls.map((r) => r.scenarioId)).toEqual(['sc-1', 'sc-2'])
    // A 发出去了;B 留在队列(现在是第一条),带着提示与刷新键
    expect(w.findAll('[data-testid^="queue-item-"]')).toHaveLength(1)
    expect(w.get('[data-testid="queue-item-0"]').text()).toContain('sc-2')
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    expect(w.find('[data-testid="scheme-refresh-0"]').exists()).toBe(true)
    const said = warn.mock.calls.map((c) => (typeof c[0] === 'string' ? c[0] : c[0]?.message)).join('｜')
    expect(said).toContain('1/2 条已发起')
    expect(said).toContain('1 条未发起(方案与入队时不同)')
    w.unmount()
  })

  it('P2-01 被拒之后重取不到方案(接口报错):留在队列、结论作废,提示照出、键是「重新获取方案」', async () => {
    const warn = vi.spyOn(toast, 'warning').mockImplementation(() => 0)   // toast.warning 返回吐司 id(number)
    const w = await mountAndQueueA()
    await w.get('[data-testid="n-runs"]').setValue(3)
    await settled()
    server.schemes['sc-1'] = [scheme({ revision: 4 })]
    server.down = true                                   // 被拒后的自动重取不通

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(runScenario).toHaveBeenCalledTimes(1)
    expect(w.find('[data-testid="queue-item-0"]').exists()).toBe(true)
    // 此前按一般失败说、不出提示:预检行写着「点刷新方案」却没有键(第六份
    // 评审 P2-01 —— 死路)。现在:提示照出(依据是预检的冲突结论,不靠重取到
    // 的一份),键是「重新获取方案」;汇总按「方案与入队时不同」说
    expect(w.get('[data-testid="scheme-stale-0"]').text()).toContain('方案在别处改过')
    expect(w.get('[data-testid="scheme-refresh-0"]').text()).toContain('重新获取方案')
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检未过')
    expect(w.get('[data-testid="runner-context-error"]').text()).toContain('第 4 版')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()
    expect(val(w, '[data-testid="n-runs"]')).toBe('3')      // 临时配置不动
    const said = warn.mock.calls.map((c) => (typeof c[0] === 'string' ? c[0] : c[0]?.message)).join('｜')
    expect(said).toContain('1 条未发起(方案与入队时不同)')
    expect(said).toContain('重新获取方案')
    expect(said).not.toContain('1 条失败')

    // 点「重新获取方案」:只取不换 —— 取到后键变回「刷新方案」,配置还在;
    // 再点才换成最新的方案(清掉方案级配置)、预检通过
    server.down = false
    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    expect(w.get('[data-testid="scheme-refresh-0"]').text()).toContain('刷新方案')
    expect(val(w, '[data-testid="n-runs"]')).toBe('3')
    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    expect(val(w, '[data-testid="n-runs"]')).toBe('1')
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检通过')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('选的方案在别处被删后才点启动:422 scheme_not_owned → 提示说「被删」,刷新后回落默认', async () => {
    vi.spyOn(toast, 'warning').mockImplementation(() => 0)
    server.schemes['sc-1'] = [DEFAULT_A(), CUSTOM()]
    const w = await mountAndQueueA()
    await w.get('[data-testid="queue-scheme"]').setValue('s-custom')
    await settled()
    server.schemes['sc-1'] = [DEFAULT_A()]               // 自建方案被删,执行器不知道

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(w.find('[data-testid="queue-item-0"]').exists()).toBe(true)
    expect(w.get('[data-testid="scheme-stale-0"]').text()).toContain('被删')

    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    expect(val(w, '[data-testid="queue-scheme"]')).toBe('default')
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRunFor('sc-1').schemeId).toBe('default')
    expect(w.find('[data-testid="queue-item-0"]').exists()).toBe(false)
    w.unmount()
  })

  it('方案在别处被标了待修复之后才点启动:409 scheme_repair_required → 提示;刷新后预检说「方案待修复」、不可启动', async () => {
    vi.spyOn(toast, 'warning').mockImplementation(() => 0)
    const w = await mountAndQueueA()
    server.schemes['sc-1'] = [scheme({ ...BASE_A(), revision: 4, repairStatus: 'blocked' })]

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(runScenario).toHaveBeenCalledTimes(1)
    expect(w.find('[data-testid="queue-item-0"]').exists()).toBe(true)
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    const said = vi.mocked(toast.warning).mock.calls
      .map((c) => (typeof c[0] === 'string' ? c[0] : c[0]?.message)).join('｜')
    expect(said).toContain('1 条未发起(方案与入队时不同)')

    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    const line = w.get('[data-testid="precheck-0"]')
    expect(line.text()).toContain('方案待修复')
    expect(line.get('a.pc-fix[href]').attributes('href')).toBe('/scenarios/sc-1/schemes?scheme=default')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it('提示如实说:这条还是入队时的方案,发起时后端会核对版本,不一样就拒绝', async () => {
    const w = await mountAndQueueA()
    await changeElsewhere(w, () => {
      server.schemes['sc-1'] = [scheme({ ...BASE_A(), revision: 4, accountComboId: 7 })]
    })
    const hint = w.get('[data-testid="scheme-stale-0"]').text()
    expect(hint).toContain('入队时')
    expect(hint).toContain('核对版本')
    expect(hint).toContain('刷新方案')
  })

  // ── 2026-12-16 第五份评审:方案版本校验(预检 / 发起 / 生效预览带
  //    expectedRevision,后端在读取处比)────────────────────────────
  it('预检与发起都带条上快照的版本', async () => {
    const w = await mountAndQueueA()
    expect(vi.mocked(precheckRun).mock.calls.at(-1)?.[0][0]).toMatchObject({
      scenarioId: 'sc-1', schemeId: 'default', expectedRevision: 3,
    })
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRunFor('sc-1').expectedRevision).toBe(3)
    w.unmount()
  })

  it('快照里没有版本号:不带 expectedRevision(后端不校验,旧客户端兼容)', async () => {
    server.schemes['sc-1'] = [scheme({ revision: undefined })]
    const w = await mountAndQueueA()
    const body = vi.mocked(precheckRun).mock.calls.at(-1)?.[0][0]
    expect(body).not.toHaveProperty('expectedRevision')
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRunFor('sc-1')).not.toHaveProperty('expectedRevision')
    w.unmount()
  })

  it('预检判版本不一致:这条不可跑、文案带两边的版本号;重取方案挂到条上(提示 + 刷新键),配置不动', async () => {
    const w = await mountAndQueueA()
    await w.get('[data-testid="binding-alias"]').setValue('t24-b')
    await w.get('[data-testid="n-runs"]').setValue(3)
    await settled()
    server.schemes['sc-1'] = [scheme({
      revision: 4, serviceBindings: { 'svc-a': { alias: 't24-a' } },
    })]
    // 右栏再改一次(换回 t24-a)→ 预检带着第 3 版重跑 → 后端判不一致
    await w.get('[data-testid="binding-alias"]').setValue('t24-a')
    await settled()

    const line = w.get('[data-testid="precheck-0"]')
    const err = line.get('[data-testid="runner-context-error"]')
    expect(err.text()).toContain('第 3 版')
    expect(err.text()).toContain('第 4 版')
    expect(err.text()).toContain('发起会被同样拒绝')
    expect(line.text()).toContain('预检未过')
    expect(line.get('[data-testid="precheck-blocked"]').text()).toContain('不会发起')
    // 版本对不上靠「刷新方案」,不给「重新预检」(带着旧版本重检还是不一致)
    expect(line.find('[data-testid="precheck-retry-0"]').exists()).toBe(false)
    // 重取到的一份挂在条上:卡片出提示与刷新键;右栏的临时配置没被动
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    expect(val(w, '[data-testid="binding-alias"]')).toBe('t24-a')
    expect(val(w, '[data-testid="n-runs"]')).toBe('3')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()

    // 刷新后按新方案重跑预检:通过,可启动
    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    expect(w.find('[data-testid="runner-context-error"]').exists()).toBe(false)
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检通过')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('生效预览判版本不一致:预览请求带快照的版本,弹层显示后端的话,卡片出提示与刷新键', async () => {
    vi.mocked(previewEffectiveConfig).mockImplementation(async (body) => {
      if (versionMismatch(body)) throw conflictError(body)
      return { env: null, services: {}, auths: {}, missingAuths: [], carry: {}, carryDefaults: {} }
    })
    servePrecheck()
    const w = mountRunner(true)                        // 真弹层(不桩)
    await settled()
    await w.get('[data-testid="runner-open-picker"]').trigger('click')
    await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
    await settled()
    server.schemes['sc-1'] = [scheme({ revision: 4 })]
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(false)

    await w.get('[data-testid="run-preview-open"]').trigger('click')
    await settled()
    expect(vi.mocked(previewEffectiveConfig).mock.calls.at(-1)?.[0])
      .toMatchObject({ scenarioId: 'sc-1', schemeId: 'default', expectedRevision: 3, expectedSchemeUid: 'uid-default' })
    expect(w.get('[data-testid="preview-error"]').text()).toContain('第 3 版')
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    expect(w.find('[data-testid="scheme-refresh-0"]').exists()).toBe(true)
    w.unmount()
  })

  it('生效预览没判冲突(方案没变):卡片不出提示', async () => {
    vi.mocked(previewEffectiveConfig).mockResolvedValue({
      env: null, services: {}, auths: {}, missingAuths: [], carry: {}, carryDefaults: {},
    })
    servePrecheck()
    const w = mountRunner(true)
    await settled()
    await w.get('[data-testid="runner-open-picker"]').trigger('click')
    await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
    await settled()
    await w.get('[data-testid="run-preview-open"]').trigger('click')
    await settled()
    expect(w.find('[data-testid="preview-error"]').exists()).toBe(false)
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(false)
    w.unmount()
  })

  // ── 2026-12-16 第五份评审 P1-01:只核对所选方案 ──────────────────
  // 此前比的是整份方案列表:别人给这个场景新增 / 修改 / 删除了一个与这条
  // 无关的方案,这条就被提示「方案在别处改过」、启动被拦;点「刷新方案」
  // 还把右栏里调好的临时配置冲掉(3 次回到 1 次)。多用户协作下这会越来
  // 越常见。执行一致性只看所选方案:别的方案怎么变,这条会发出什么不变。
  const OTHER = (id = 's-other'): SchemeV2 => scheme({
    schemeId: id, name: `别人的方案 ${id}`, isDefault: false, revision: 1,
    dataSetSelection: [], serviceBindings: {}, options: {},
  })
  const optionIds = (w: ReturnType<typeof mountRunner>): string[] =>
    w.get('[data-testid="queue-scheme"]').findAll('option').map((o) => o.attributes('value')!)

  it.each<[string, (before: SchemeV2[]) => SchemeV2[], string[]]>([
    ['新增', (b) => [...b, OTHER('s-x')], ['default', 's-other', 's-x']],
    ['修改', (b) => b.map((s) => (s.schemeId === 's-other' ? { ...s, name: '别人改了名' } : s)),
      ['default', 's-other']],
    ['删除', (b) => b.filter((s) => s.schemeId !== 's-other'), ['default']],
  ])('别人%s了一个无关方案:不出提示,可选列表更新,临时配置保留,照常发起', async (_label, mutate, ids) => {
    server.schemes['sc-1'] = [DEFAULT_A(), OTHER()]      // 入队时服务端就带着那个无关方案
    const w = await mountAndQueueA()
    await w.get('[data-testid="binding-alias"]').setValue('t24-b')
    await w.get('[data-testid="n-runs"]').setValue(3)
    await settled()
    expect(optionIds(w)).toEqual(['default', 's-other'])
    expect(w.get('[data-testid="queue-item-0"]').text()).toContain('已定制')

    server.schemes['sc-1'] = mutate([DEFAULT_A(), OTHER()])   // 别处动了那个无关方案
    await changeElsewhere(w, () => { /* 改动已经在上面做了 */ })
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(false)
    expect(w.find('[data-testid="scheme-refresh-0"]').exists()).toBe(false)
    expect(optionIds(w)).toEqual(ids)                    // 可选列表跟着最新
    expect(val(w, '[data-testid="binding-alias"]')).toBe('t24-b')   // 临时配置都在
    expect(val(w, '[data-testid="n-runs"]')).toBe('3')
    expect(w.get('[data-testid="queue-item-0"]').text()).toContain('已定制')

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRunFor('sc-1').serviceBindings).toEqual({ 'svc-a': { alias: 't24-b' } })
    expect(lastRunFor('sc-1').runOptions).toEqual({ n_runs: 3 })
    w.unmount()
  })

  it('后端的版本核对也只看所选方案:别的方案变了(没重取过)不拦', async () => {
    const w = await mountAndQueueA()
    server.schemes['sc-1'] = [DEFAULT_A(), OTHER(), OTHER('s-x')]
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRunFor('sc-1')).toBeDefined()
    expect(w.find('[data-testid="queue-item-0"]').exists()).toBe(false)   // 发出去了
    w.unmount()
  })

  it('所选的方案被删:提示说清是「被删」;刷新后回落默认', async () => {
    server.schemes['sc-1'] = [DEFAULT_A(), CUSTOM()]
    const w = await mountAndQueueA()
    await w.get('[data-testid="queue-scheme"]').setValue('s-custom')
    await settled()
    await changeElsewhere(w, () => { server.schemes['sc-1'] = [DEFAULT_A()] })
    expect(w.get('[data-testid="scheme-stale-0"]').text()).toContain('被删')
    expect(w.get('[data-testid="scheme-refresh-0"]').text()).toContain('刷新')
    w.unmount()
  })
})

// ── 2026-12-17 第六份外部评审(台账 §3.107)────────────────────────
// P1-01 版本 = 实体 + 修订;P2-01 重取失败后的恢复入口;P2-02 派发判冲突
// 的那一刻旧预检结论作废。
describe('Runner × RunConfigPanel:第六份评审 —— 实体 + 修订、冲突后结论作废、恢复入口', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    useAuthStore().projects = [
      { id: 7, name: '示例项目', kind: 'normal', role: 'member' },
    ] as never
    vi.clearAllMocks()
    seedServer()
    serveRunScenario()
  })

  const saidOf = (spy: { mock: { calls: unknown[][] } }): string =>
    spy.mock.calls.map((c) => (typeof c[0] === 'string' ? c[0] : (c[0] as { message?: string } | undefined)?.message)).join('｜')

  it('P2-02 发起被后端判版本冲突(重取成功):旧的「预检通过」立刻作废 —— 未过、不计可跑、启动键禁用', async () => {
    const warn = vi.spyOn(toast, 'warning').mockImplementation(() => 0)
    const w = await mountAndQueueA()
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检通过')
    server.schemes['sc-1'] = [scheme({ revision: 4 })]       // 预检之后、发起之前被改

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(runScenario).toHaveBeenCalledTimes(1)
    // 此前卡片仍写「预检通过」、启动条仍把它算作可跑、启动键还能点(再点
    // 再被拒)。现在:预检按当前上下文重跑,后端给的是版本冲突
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检未过')
    expect(w.get('[data-testid="runner-context-error"]').text()).toContain('第 3 版')
    expect(w.get('[data-testid="runner-context-error"]').text()).toContain('第 4 版')
    expect(w.find('[data-testid="precheck-retry-0"]').exists()).toBe(false)
    expect(w.get('[data-testid="runner-launch"]').text()).toContain('启动可跑的 0 条')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()
    // 提示与「刷新方案」照出;临时配置不动
    expect(w.get('[data-testid="scheme-stale-0"]').text()).toContain('方案在别处改过')
    expect(w.get('[data-testid="scheme-refresh-0"]').text()).toContain('刷新方案')
    expect(saidOf(warn)).toContain('1 条未发起(方案与入队时不同)')
    // 重取只发一次:入队那一次 + 被拒后那一次(预检重跑判冲突,与发起被拒
    // 共用在途的那一次重取,不重复请求)
    expect(vi.mocked(listRunSchemes).mock.calls.filter(([sid]) => sid === 'sc-1')).toHaveLength(2)

    // 刷新后按新方案重跑预检:通过,可启动;发出的请求带新的「实体 + 修订」
    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检通过')
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRunFor('sc-1')).toMatchObject({ expectedRevision: 4, expectedSchemeUid: 'uid-default' })
    expect(w.find('[data-testid="queue-item-0"]').exists()).toBe(false)
    w.unmount()
  })

  it('P2-02 生效预览判版本冲突后:预检结论同样作废(未过、不可启动),不只出提示', async () => {
    vi.mocked(previewEffectiveConfig).mockImplementation(async (body) => {
      if (versionMismatch(body)) throw conflictError(body)
      return { env: null, services: {}, auths: {}, missingAuths: [], carry: {}, carryDefaults: {} }
    })
    servePrecheck()
    const w = mountRunner(true)
    await settled()
    await w.get('[data-testid="runner-open-picker"]').trigger('click')
    await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
    await settled()
    server.schemes['sc-1'] = [scheme({ revision: 4 })]
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检通过')

    await w.get('[data-testid="run-preview-open"]').trigger('click')
    await settled()
    expect(w.get('[data-testid="preview-error"]').text()).toContain('第 3 版')
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检未过')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    w.unmount()
  })

  it('P2-01 预检判冲突、自动重取失败:提示与「重新获取方案」都在;再取不到就报错、键留着、配置不动', async () => {
    const err = vi.spyOn(toast, 'error').mockImplementation(() => 0)
    const w = await mountAndQueueA()
    await w.get('[data-testid="n-runs"]').setValue(3)
    await settled()
    server.schemes['sc-1'] = [scheme({ revision: 4 })]
    server.down = true                                // 方案接口不通(自动重取失败)
    await w.get('[data-testid="binding-alias"]').setValue('t24-b')   // 右栏换绑 → 预检带着第 3 版重跑
    await settled()
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检未过')
    expect(w.get('[data-testid="scheme-stale-0"]').text()).toContain('方案在别处改过')
    expect(w.get('[data-testid="scheme-refresh-0"]').text()).toContain('重新获取方案')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()

    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')   // 还是取不到
    await settled()
    expect(saidOf(err)).toContain('重新获取方案失败')
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    expect(w.get('[data-testid="scheme-refresh-0"]').text()).toContain('重新获取方案')
    expect(val(w, '[data-testid="n-runs"]')).toBe('3')  // 快照与临时配置都没动
    expect(val(w, '[data-testid="binding-alias"]')).toBe('t24-b')

    server.down = false
    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')   // 这次取到了
    await settled()
    expect(w.get('[data-testid="scheme-refresh-0"]').text()).toContain('刷新方案')
    expect(val(w, '[data-testid="n-runs"]')).toBe('3')
    w.unmount()
  })

  it('「重新获取方案」取到的一份与条上的快照一致(别处又改了回去):没有可换的,结论按现状重算,提示撤掉', async () => {
    const w = await mountAndQueueA()
    server.schemes['sc-1'] = [scheme({ revision: 4 })]
    server.down = true
    await w.get('[data-testid="binding-alias"]').setValue('t24-b')   // 预检带着第 3 版重跑 → 冲突
    await settled()
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检未过')
    expect(w.get('[data-testid="scheme-refresh-0"]').text()).toContain('重新获取方案')

    server.schemes['sc-1'] = [DEFAULT_A()]              // 别处改了回去(第 3 版,实体相同)
    server.down = false
    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(false)
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检通过')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('P1-01 删除后同号重建(实体不同、修订相同):预检判冲突并说是「重建」,提示与请求都按实体', async () => {
    server.schemes['sc-1'] = [DEFAULT_A(), CUSTOM()]
    const w = await mountAndQueueA()
    await w.get('[data-testid="queue-scheme"]').setValue('s-custom')
    await settled()
    // 别处:删掉自建方案,又在同一个编号上重建 —— 名字、修订都相同,只有实体
    // 不同。只比修订(或读面上的任何别的字段)会放行:两个方案可以绑着完全
    // 不同的账户组合
    server.schemes['sc-1'] = [DEFAULT_A(), { ...CUSTOM(), schemeUid: 'uid-reborn' }]
    await changeElsewhere(w, () => { /* 改动已经在上面做了 */ })
    expect(w.get('[data-testid="scheme-stale-0"]').text()).toContain('删除后重建')
    expect(w.get('[data-testid="scheme-refresh-0"]').text()).toContain('刷新方案')

    // 不刷新就启动(场景二照常发起,这里只看场景一):请求带条上快照的
    // 「实体 + 修订」,后端按实体判冲突
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(runsFor('sc-1')).toHaveLength(1)
    expect(lastRunFor('sc-1')).toMatchObject({ expectedRevision: 2, expectedSchemeUid: 'uid-s-custom' })
    expect(w.get('[data-testid="runner-context-error"]').text()).toContain('删除后重建')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()

    // 刷新成重建后的那个方案:预检通过,请求带新的实体
    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检通过')
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(runsFor('sc-1')).toHaveLength(2)
    expect(lastRunFor('sc-1')).toMatchObject({ expectedRevision: 2, expectedSchemeUid: 'uid-reborn' })
    expect(w.find('[data-testid^="queue-item-"]').exists()).toBe(false)
    w.unmount()
  })

  it('预检与发起成对带「实体 + 修订」;快照缺任一样就都不带(后端 422 半对)', async () => {
    server.schemes['sc-1'] = [scheme({ schemeUid: undefined })]     // 旧后端的读面:没有实体
    const w = await mountAndQueueA()
    expect(vi.mocked(precheckRun).mock.calls.at(-1)?.[0][0]).not.toHaveProperty('expectedRevision')
    expect(vi.mocked(precheckRun).mock.calls.at(-1)?.[0][0]).not.toHaveProperty('expectedSchemeUid')
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRunFor('sc-1')).not.toHaveProperty('expectedRevision')
    expect(lastRunFor('sc-1')).not.toHaveProperty('expectedSchemeUid')
    w.unmount()
  })

  it('方案被删、重取又取不到:没有可比的一份,提示仍说「被删」,键是「重新获取方案」;取到后回落默认', async () => {
    vi.spyOn(toast, 'warning').mockImplementation(() => 0)
    server.schemes['sc-1'] = [DEFAULT_A(), CUSTOM()]
    const w = await mountAndQueueA()
    await w.get('[data-testid="queue-scheme"]').setValue('s-custom')
    await settled()
    server.schemes['sc-1'] = [DEFAULT_A()]               // 自建方案被删,执行器不知道
    server.down = true                                   // 方案接口不通

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(w.get('[data-testid="scheme-stale-0"]').text()).toContain('被删')
    expect(w.get('[data-testid="scheme-stale-0"]').text()).not.toContain('回落到默认方案')   // 还没有一份可回落
    expect(w.get('[data-testid="scheme-refresh-0"]').text()).toContain('重新获取方案')
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('方案已被删除')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()

    server.down = false
    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')   // 取到:键变「刷新方案」,说清回落
    await settled()
    expect(w.get('[data-testid="scheme-stale-0"]').text()).toContain('回落到默认方案')
    expect(w.get('[data-testid="scheme-refresh-0"]').text()).toContain('刷新方案')
    expect(val(w, '[data-testid="queue-scheme"]')).toBe('s-custom')    // 这一步只取不换
    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    expect(val(w, '[data-testid="queue-scheme"]')).toBe('default')
    w.unmount()
  })

  it('路由层查过之后方案才被删:404 run_scheme_not_found → 提示「被删」、留在队列、结论作废(不回落默认方案)', async () => {
    vi.spyOn(toast, 'warning').mockImplementation(() => 0)
    vi.mocked(runScenario).mockImplementation(async () => {
      throw new ApiError(404, 'run_scheme_not_found', '执行方案不存在或不属于该场景: s-custom')
    })
    server.schemes['sc-1'] = [DEFAULT_A(), CUSTOM()]
    const w = await mountAndQueueA()
    await w.get('[data-testid="queue-scheme"]').setValue('s-custom')
    await settled()
    server.schemes['sc-1'] = [DEFAULT_A()]               // 派发段读之前被删,执行器不知道

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(runScenario).toHaveBeenCalledTimes(1)
    expect(lastRunFor('sc-1').schemeId).toBe('s-custom')
    expect(w.find('[data-testid="queue-item-0"]').exists()).toBe(true)
    expect(w.get('[data-testid="scheme-stale-0"]').text()).toContain('被删')
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检未过')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })
})
