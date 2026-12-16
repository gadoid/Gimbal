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
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Ref } from 'vue'
import Runner from '@/views/Runner.vue'
import { listRunSchemes, precheckRun, runScenario } from '@/api/scenario-composer'
import type { PrecheckItem, PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import { useAuthStore } from '@/stores/auth'
import { toast } from '@/utils/toast'

/** 「服务端的方案」:按场景号存;用例在两步之间改它 */
const server = vi.hoisted(() => ({
  schemes: {} as Record<string, SchemeV2[]>,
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
    listRunSchemes: vi.fn(async (sid: string) =>
      JSON.parse(JSON.stringify(server.schemes[sid] ?? [])) as SchemeV2[]),
    precheckRun: vi.fn(),
    runScenario: vi.fn().mockResolvedValue({ runId: 'r', executionId: 1 }),
  }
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

function scheme(over: Partial<SchemeV2>): SchemeV2 {
  return {
    schemeId: 'default', name: '默认', isDefault: true, revision: 3,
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

function mountRunner() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { template: '<div/>' } },
      { path: '/executions', component: { template: '<div/>' } }],
  })
  return mount(Runner, {
    global: {
      plugins: [router],
      stubs: { EffectivePreviewDialog: true, QTip: true },
    },
  })
}

async function settled(): Promise<void> {
  for (let i = 0; i < 4; i++) await flushPromises()
}

/** 服务端:两个场景各一份默认方案(A 的默认方案绑 t24-a) */
function seedServer(): void {
  server.schemes = {
    'sc-1': [DEFAULT_A()],
    'sc-2': [scheme({ serviceBindings: {} })],
  }
}

async function mountAndQueueA() {
  vi.mocked(precheckRun).mockImplementation(async ([it]) => [pc(it?.schemeId ?? 'default')])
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
  })

  it('切回后右栏显示的 = 条上的快照;卡片提示方案有更新;不刷新就启动会被发起前的核对拦下', async () => {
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

    // 不刷新就点启动:发起前核对发现方案变了,这条不发(第四份评审 P2-01;
    // 此前这里断言的是「发出去的就是看到的 t24-a」—— 快照锁不住账户组合,
    // 带着旧快照发起不再被允许,得先刷新)
    vi.spyOn(toast, 'warning').mockImplementation(() => 0)   // toast.warning 返回吐司 id(number)
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    // 队列里还有场景二那条(没被改过,照常发起);A 没发、留在队列第一条
    const sent = vi.mocked(runScenario).mock.calls.map((c) =>
      (c[0] as unknown as { scenarioId: string }).scenarioId)
    expect(sent).toEqual(['sc-2'])
    expect(w.get('[data-testid="queue-item-0"]').text()).toContain('sc-1')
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
    // 预检请求体里没有组合(后端按 schemeId 自己读),指纹没变;但结论必须
    // 按新方案重算 —— 否则新方案顶着旧方案的预检结论
    expect(vi.mocked(precheckRun).mock.calls.length).toBe(before + 1)
    w.unmount()
  })

  it('P2-01 启动前再核对一次方案:入队后被改过的那条不发起,留在队列并出提示', async () => {
    const warn = vi.spyOn(toast, 'warning').mockImplementation(() => 0)   // toast.warning 返回吐司 id(number)
    const w = await mountAndQueueA()
    // 别处改了 A 的默认方案。队列里只有这一条,没有「切走再切回」,执行器
    // 还不知道 —— 卡片上没有提示
    server.schemes['sc-1'] = [scheme({
      revision: 4, serviceBindings: { 'svc-a': { alias: 't24-b' } },
    })]
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(false)

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(runScenario).not.toHaveBeenCalled()
    expect(w.find('[data-testid="queue-item-0"]').exists()).toBe(true)
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    const said = warn.mock.calls.map((c) => (typeof c[0] === 'string' ? c[0] : c[0]?.message)).join('｜')
    expect(said).toContain('方案在别处改过')
    expect(said).not.toContain('已发起 0 条')          // 一条都没发,就不摆「发起」的架子
    expect(warn).toHaveBeenCalledTimes(1)

    // 刷新成最新方案再启动:按新方案的绑定发出
    await w.get('[data-testid="scheme-refresh-0"]').trigger('click')
    await settled()
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRunFor('sc-1').serviceBindings).toEqual({ 'svc-a': { alias: 't24-b' } })
    w.unmount()
  })

  it('P2-01 启动前的核对只拦被改过的那一条;没改过的照常发起', async () => {
    const warn = vi.spyOn(toast, 'warning').mockImplementation(() => 0)   // toast.warning 返回吐司 id(number)
    const w = await mountAndQueueA()
    await w.get('[data-testid="runner-add-btn-sc-2"]').trigger('click')
    await settled()
    server.schemes['sc-2'] = [scheme({ name: '默认(改了名)' })]   // 只有 B 的变了

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    const sent = vi.mocked(runScenario).mock.calls.map((c) =>
      (c[0] as unknown as { scenarioId: string }).scenarioId)
    expect(sent).toEqual(['sc-1'])
    // B 留在队列(现在是第一条),带着提示与刷新键
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(true)
    expect(w.find('[data-testid="scheme-refresh-0"]').exists()).toBe(true)
    const said = warn.mock.calls.map((c) => (typeof c[0] === 'string' ? c[0] : c[0]?.message)).join('｜')
    expect(said).toContain('已发起 1 条')
    w.unmount()
  })

  it('P2-01 启动前取不到方案(接口报错):整批不发起,条目都留在队列', async () => {
    vi.spyOn(toast, 'warning').mockImplementation(() => 0)   // toast.warning 返回吐司 id(number)
    const w = await mountAndQueueA()
    vi.mocked(listRunSchemes).mockRejectedValueOnce(new Error('network down'))

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(runScenario).not.toHaveBeenCalled()
    expect(w.find('[data-testid="queue-item-0"]').exists()).toBe(true)
    // 没有误判成「方案在别处改过」
    expect(w.find('[data-testid="scheme-stale-0"]').exists()).toBe(false)
    w.unmount()
  })

  it('提示如实说:这条还是入队时的方案,启动前会核对,不一样就不发起', async () => {
    const w = await mountAndQueueA()
    await changeElsewhere(w, () => {
      server.schemes['sc-1'] = [scheme({ ...BASE_A(), revision: 4, accountComboId: 7 })]
    })
    const hint = w.get('[data-testid="scheme-stale-0"]').text()
    expect(hint).toContain('入队时')
    expect(hint).toContain('启动前')
    expect(hint).toContain('刷新方案')
    w.unmount()
  })
})
