/**
 * Runner 队列配置状态 —— 执行级配置与方案级配置分开存,点击启动即定版。
 *
 * 2026-12-15 第二轮外部评审:
 * - P1-01:右栏显示 B 时在 A 的卡片上换方案,`item.payload = null` 把整个
 *   payload 清掉,连带丢掉 A 已选的项目凭证 —— 凭证来源是执行级的选择,
 *   不跟方案走(RunConfigPanel 自己的注释就这么写),换方案只该重置方案级
 *   配置。
 * - P1-02:启动只复制了数组、元素仍是响应式引用,请求体在循环里逐条现读;
 *   第一条请求未返回时改第二条,第二条就按改后的配置发出。用户点启动那
 *   一刻确认的配置必须原样发出:整批请求体当场定版(深拷贝脱离响应式),
 *   发起期间队列与右栏整块锁定。
 *
 * 与 Runner.panel-sync 同款:不桩 RunConfigPanel(要的就是真实面板 →
 * 队列条 → 发起请求这条链)。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import type { Ref } from 'vue'
import Runner from '@/views/Runner.vue'
import { listRunSchemes, precheckRun, runScenario } from '@/api/scenario-composer'
import type {
  PrecheckItem, PrecheckResult, RunScenarioResult, SchemeV2,
} from '@/api/scenario-composer'
import { ApiError } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { toast } from '@/utils/toast'

/** 挂起的发起请求的放手函数(类型跟 runScenario 的返回对齐) */
type ResolveRun = (v: RunScenarioResult) => void

const SCHEMES = vi.hoisted((): SchemeV2[] => [
  {
    schemeId: 'default', name: '默认', isDefault: true,
    dataSetSelection: [], injectionEntryIds: [], serviceBindings: {}, options: {},
  },
  {
    schemeId: 's-custom', name: '仓管员视角', isDefault: false,
    dataSetSelection: [{ datasetId: 'ds-9' }], injectionEntryIds: [],
    serviceBindings: {}, options: { n_runs: 2, parallel: 3 },
  },
])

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
    listRunSchemes: vi.fn().mockResolvedValue(SCHEMES),
    precheckRun: vi.fn(),
    runScenario: vi.fn().mockResolvedValue({ runId: 'r', executionId: 1 }),
  }
})

vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: vi.fn().mockResolvedValue([]),
}))

/** svc-a 的两个同基别名:右栏「用户与服务」的绑定下拉候选 */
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

/** 装配体桩的控制面:hold 非 null 时下一次 load 挂起到它落定,并以它的值
 *  作返回值(true = 落定并填场景;false = 晚到作废 / 失败);schemes 非 null
 *  时装配体交给右栏的方案表用它(真实链路里右栏与队列条读的是同一份);
 *  refs 拿到装配体的状态引用(用例直接断言「装配体此刻拿着哪个场景」) */
const assemblyCtl = vi.hoisted(() => ({
  hold: null as Promise<boolean> | null,
  load: null as ReturnType<typeof vi.fn> | null,
  schemes: null as SchemeV2[] | null,
  refs: null as null | {
    scenario: Ref<Record<string, unknown> | null>
    loading: Ref<boolean>
    loadError: Ref<string>
    invalidate: ReturnType<typeof vi.fn>
  },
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
      // 作废代次:invalidate() 一次加一,在途的那次 load 落定时按它丢弃、
      // 不写任何状态 —— 与真装配体的请求序号同语义。这里只桩行为,规则
      // 本身由 useRunAssembly.test 守
      let gen = 0
      const invalidate = vi.fn(() => {
        gen += 1
        loading.value = false
        loadError.value = ''
      })
      const load = vi.fn(async (): Promise<boolean> => {
        const mine = gen
        // 请求发出时的场景号:响应带的是它的数据(晚到时选中条可能已经换了)
        const want = sid.value
        const held = assemblyCtl.hold
        assemblyCtl.hold = null
        loading.value = true
        const ok = held ? await held : await Promise.resolve(true)
        if (mine !== gen) return false
        if (ok) {
          scenario.value = {
            meta: { scenarioId: want, name: '场景' },
            projectId: 7, stepCount: 2,
          }
          schemes.value = assemblyCtl.schemes ?? SCHEMES
        }
        loading.value = false
        return ok
      })
      assemblyCtl.load = load
      assemblyCtl.refs = { scenario, loading, loadError, invalidate }
      return {
        load, invalidate, loading, loadError, scenario, schemes,
        dataSets: ref([]), registry: ref({ entries: [] }),
        serviceRows: ref([{ service: 'svc-a', declaredUrl: null }]),
        stepNames: ref(['登录', '下单']), surface: { deadIds: ref([]) },
      }
    },
  }
})

function pc(schemeId: string, over: Partial<PrecheckResult> = {}): PrecheckResult {
  return {
    scenarioId: 'sc-1', schemeId, found: true, schemeFound: true, schemeValid: true,
    deadDatasetIds: [], danglingEntryIds: [], unboundServices: [],
    builtinAuthShadowed: [], ...over,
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

/** 等到异步链落定(入队 → 预检;选中 → 装配 → 右栏面板挂载) */
async function settled(): Promise<void> {
  for (let i = 0; i < 4; i++) await flushPromises()
}

/** 预检桩:缺省按方案回「通过」;用例要特定结论的经 impl 给(入队那一次
 *  就要走它 —— 不能在挂载后另设,那会把入队预检的桩冲掉) */
type PrecheckImpl = (it: PrecheckItem | undefined) => PrecheckResult

async function mountWithPicker(impl?: PrecheckImpl) {
  vi.mocked(precheckRun).mockImplementation(async ([it]) => [impl ? impl(it) : pc(it?.schemeId ?? 'default')])
  const w = mountRunner()
  await settled()
  await w.get('[data-testid="runner-open-picker"]').trigger('click')
  return w
}

/** 入队一条并等右栏面板挂好(别名表也落定 —— 绑定下拉要它) */
async function mountAndQueue(sid = 'sc-1', impl?: PrecheckImpl) {
  const w = await mountWithPicker(impl)
  await w.get(`[data-testid="runner-add-btn-${sid}"`).trigger('click')
  await settled()
  expect(w.find('[data-testid="run-preview-open"]').exists()).toBe(true)   // 真面板在
  return w
}

/** 发起请求的 (scenarioId, schemeId, credentialSource, runOptions) 四元组 */
function launched(): Array<[string, string | undefined, string | undefined, unknown]> {
  return vi.mocked(runScenario).mock.calls.map(([r]) =>
    [r.scenarioId, r.schemeId, r.credentialSource, r.runOptions])
}

function credentialValue(w: ReturnType<typeof mountRunner>): string {
  return (w.get('[data-testid="credential-source"]').element as HTMLSelectElement).value
}

describe('Runner 队列配置状态:执行级与方案级分开存', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    useAuthStore().projects = [
      { id: 7, name: '示例项目', kind: 'normal', role: 'member' },
    ] as never
    vi.clearAllMocks()
    assemblyCtl.hold = null
    assemblyCtl.load = null
    assemblyCtl.schemes = null
    assemblyCtl.refs = null
    vi.mocked(runScenario).mockResolvedValue({ runId: 'r', executionId: 1 })
    // 方案桩回到缺省(clearAllMocks 不重置实现;用例里换过桩的不带进下一条)
    vi.mocked(listRunSchemes).mockResolvedValue(SCHEMES)
  })

  it('P2-01 旧场景的装配晚到作废时不记为「已装配」:切回去会重新装配', async () => {
    let release!: (ok: boolean) => void
    assemblyCtl.hold = new Promise<boolean>((r) => { release = r })
    const w = await mountWithPicker()
    await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')   // A:装配悬着
    await flushPromises()
    expect(w.text()).toContain('装配取数中')

    // 再入 B(选中条切到 B):B 的装配照常落定
    await w.get('[data-testid="runner-add-btn-sc-2"]').trigger('click')
    await settled()
    const load = assemblyCtl.load!
    expect(load).toHaveBeenCalledTimes(2)
    expect(w.text()).not.toContain('装配取数中')

    // A 的装配此刻才回来 —— 期间已切到 B,这次作废
    release(false)
    await settled()

    // 切回 A:必须重新装配(此前作废的那次会被记成「A 已装配」,这里就
    // 不再取数,右栏留着的是 B 的场景与方案)
    await w.get('[data-testid="queue-item-0"]').trigger('click')
    await settled()
    expect(load).toHaveBeenCalledTimes(3)
    w.unmount()
  })

  it('P1-01 右栏显示 B 时在 A 的卡片上换方案 → A 的项目凭证不丢', async () => {
    const w = await mountAndQueue()                       // A = sc-1,右栏显示 A
    await w.get('[data-testid="credential-source"]').setValue('project')
    await settled()
    expect(w.get('[data-testid="queue-item-0"]').text()).toContain('已定制')

    // 再入一条 B(自动成为选中条,右栏切到 B;B 的凭证来源是干净的)
    await w.get('[data-testid="runner-add-btn-sc-2"]').trigger('click')
    await settled()
    expect(credentialValue(w)).toBe('personal')

    // 在 A 的卡片上换方案(右栏仍显示 B):只重置方案级配置
    await w.get('[data-testid="queue-item-0"] [data-testid="queue-scheme"]')
      .setValue('s-custom')
    await settled()
    expect(w.get('[data-testid="queue-item-0"]').text()).toContain('已定制')
    // 这次换方案触发的预检,带的也是 A 自己的生效上下文(项目凭证没丢)
    expect(precheckRun).toHaveBeenLastCalledWith([{
      scenarioId: 'sc-1', schemeId: 's-custom',
      serviceBindings: {}, credentialSource: 'project',
    }])
    // 选回 A:右栏回填的是「自建方案 + 项目凭证」
    await w.get('[data-testid="queue-item-0"]').trigger('click')
    await settled()
    expect(credentialValue(w)).toBe('project')

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(launched()).toEqual([
      ['sc-1', 's-custom', 'project', { n_runs: 2, parallel: 3 }],
      ['sc-2', 'default', undefined, undefined],
    ])
    w.unmount()
  })

  it('切回个人凭证是显式改动:存回后发起不带 credentialSource', async () => {
    const w = await mountAndQueue()
    await w.get('[data-testid="credential-source"]').setValue('project')
    await settled()
    await w.get('[data-testid="credential-source"]').setValue('personal')
    await settled()
    expect(w.get('[data-testid="queue-item-0"]').text()).not.toContain('已定制')

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(launched()).toEqual([['sc-1', 'default', undefined, undefined]])
    w.unmount()
  })

  it('P1-02 点击启动即定版:第一条请求未返回时改第二条,第二条发出的仍是启动那一刻的那份', async () => {
    let release!: ResolveRun
    vi.mocked(runScenario).mockImplementationOnce(
      () => new Promise<RunScenarioResult>((r) => { release = r }))
    const w = await mountAndQueue()                       // A = sc-1
    await w.get('[data-testid="runner-add-btn-sc-2"]').trigger('click')   // B = sc-2,选中
    await settled()

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await flushPromises()
    expect(runScenario).toHaveBeenCalledTimes(1)          // 第一条悬着

    // 发起期间改第二条(当前选中):凭证来源、次数、卡片上的方案
    await w.get('[data-testid="credential-source"]').setValue('project')
    await w.get('[data-testid="n-runs"]').setValue(4)
    await w.get('[data-testid="queue-item-1"] [data-testid="queue-scheme"]')
      .setValue('s-custom')
    await settled()

    release({ runId: 'r1', executionId: 1 })
    await settled()
    expect(launched()).toEqual([
      ['sc-1', 'default', undefined, undefined],
      ['sc-2', 'default', undefined, undefined],         // 没有项目凭证、没有次数、没换方案
    ])
    w.unmount()
  })

  it('发起期间队列与右栏整块锁定(inert),发起结束即解除', async () => {
    let release!: ResolveRun
    vi.mocked(runScenario).mockImplementationOnce(
      () => new Promise<RunScenarioResult>((r) => { release = r }))
    const w = await mountAndQueue()
    expect(w.get('[data-testid="runner-queue"]').attributes('inert')).toBeUndefined()
    expect(w.get('[data-testid="runner-panel"]').attributes('inert')).toBeUndefined()

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="runner-queue"]').attributes('inert')).toBeDefined()
    expect(w.get('[data-testid="runner-panel"]').attributes('inert')).toBeDefined()
    // 悬着的请求此刻引用的队列条,即使被改也改不到已定版的请求
    release({ runId: 'r1', executionId: 1 })
    await settled()
    // 发起完成后整批移出队列:锁定随 launching 解除(队列空,锁定属性不在)
    expect(w.find('[data-testid="runner-queue"]').attributes('inert')).toBeUndefined()
    w.unmount()
  })
})

describe('Runner 预检入参与发起同源(2026-12-15 第二轮评审 P1-03)', () => {
  // 此前预检只带 scenarioId / schemeId / execConfigId:右栏的临时换绑与
  // 凭证来源进不了预检,后端按方案原值判 —— 换绑后「预检通过但发起 409」,
  // 或方案原值跑不了、右栏修好了预检仍判跑不了(启动键禁用)。
  beforeEach(() => {
    setActivePinia(createPinia())
    useAuthStore().projects = [
      { id: 7, name: '示例项目', kind: 'normal', role: 'member' },
    ] as never
    vi.clearAllMocks()
    assemblyCtl.hold = null
    assemblyCtl.load = null
    assemblyCtl.schemes = null
    assemblyCtl.refs = null
    vi.mocked(runScenario).mockResolvedValue({ runId: 'r', executionId: 1 })
    // 方案桩回到缺省(clearAllMocks 不重置实现;用例里换过桩的不带进下一条)
    vi.mocked(listRunSchemes).mockResolvedValue(SCHEMES)
  })

  function precheckCount(): number {
    return vi.mocked(precheckRun).mock.calls.length
  }

  it('入队那次就带生效上下文:serviceBindings(空也显式带)与凭证来源', async () => {
    const w = await mountAndQueue()
    expect(precheckRun).toHaveBeenLastCalledWith([{
      scenarioId: 'sc-1', schemeId: 'default',
      serviceBindings: {}, credentialSource: 'personal',
    }])
    w.unmount()
  })

  it('右栏临时换绑 → 预检按这份绑定重跑;只改次数 / 并发不重跑;发起用同一份', async () => {
    const w = await mountAndQueue()
    const before = precheckCount()

    await w.get('[data-testid="binding-alias"]').setValue('t24-b')
    await settled()
    expect(precheckCount()).toBe(before + 1)
    expect(precheckRun).toHaveBeenLastCalledWith([{
      scenarioId: 'sc-1', schemeId: 'default',
      serviceBindings: { 'svc-a': { alias: 't24-b' } }, credentialSource: 'personal',
    }])

    // 次数 / 并发不在预检入参里:右栏照常写回队列条,但不重跑预检
    const afterBind = precheckCount()
    await w.get('[data-testid="n-runs"]').setValue(3)
    await w.get('[data-testid="parallel"]').setValue(2)
    await settled()
    expect(precheckCount()).toBe(afterBind)

    // 发起用的就是预检看的那份绑定
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    const first = vi.mocked(runScenario).mock.calls[0]![0]
    expect(first.serviceBindings).toEqual({ 'svc-a': { alias: 't24-b' } })
    w.unmount()
  })

  it('右栏切凭证来源 → 预检按所选来源重跑', async () => {
    const w = await mountAndQueue()
    const before = precheckCount()
    await w.get('[data-testid="credential-source"]').setValue('project')
    await settled()
    expect(precheckCount()).toBe(before + 1)
    expect(precheckRun).toHaveBeenLastCalledWith([{
      scenarioId: 'sc-1', schemeId: 'default',
      serviceBindings: {}, credentialSource: 'project',
    }])
    w.unmount()
  })

  it('上下文不可用(绑定别名失效):说明原因与去处、不可发起;改回去即恢复', async () => {
    // 绑了别名才判「别名不存在」;不绑(用服务键本身)照常通过
    const w = await mountAndQueue('sc-1', (it) => pc(
      it?.schemeId ?? 'default',
      it?.serviceBindings && Object.keys(it.serviceBindings).length
        ? { schemeValid: false, contextError: {
          code: 'binding_alias_unknown', message: "别名 't24-b' 不存在",
          service: 'svc-a', alias: 't24-b' } }
        : {}))
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeUndefined()

    await w.get('[data-testid="binding-alias"]').setValue('t24-b')
    await settled()
    const err = w.get('[data-testid="runner-context-error"]')
    expect(err.text()).toContain('绑定')
    expect(err.text()).toContain('右栏')
    expect(err.text()).toContain('发起会被同样拒绝')
    const line = w.get('[data-testid="precheck-0"]')
    expect(line.text()).not.toContain('这个方案跑不了')
    expect(line.text()).not.toContain('预检通过')
    // 未过的行带「重新预检」(它没有 href);在右栏能改的不给跳走链接
    expect(line.find('[data-testid="precheck-retry-0"]').exists()).toBe(true)
    expect(line.find('a.pc-fix[href]').exists()).toBe(false)
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()

    // 改回「用服务键本身」→ 绑定清空 → 预检恢复
    await w.get('[data-testid="binding-alias"]').setValue('')
    await settled()
    expect(w.find('[data-testid="runner-context-error"]').exists()).toBe(false)
    expect(w.text()).toContain('预检通过')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('登录口缺与项目池缺槽:按所选凭证来源点名;未过、不可发起(2026-12-16 第五份评审起)', async () => {
    // 此前是挂在「预检通过」下面的提示、仍可发起 —— 发起却被派发硬门 409
    // 拒(login_missing / account_missing)。后端现在带着这些信号时
    // schemeValid=false;这里故意给 schemeValid=true(旧后端的软口径),
    // 钉住执行器自己看信号:配着旧后端也不把这种条算成可跑
    const w = await mountAndQueue('sc-1', (it) => pc(it?.schemeId ?? 'default', {
      missingAuths: ['t24-a'], projectMissingAuths: ['t24-b'],
      loginMissing: [{ alias: 't24-b', system: 'svc-a', envId: 2 }],
    }))

    // 个人来源:点名个人池缺的 t24-a;项目池缺什么与这次执行无关,不显示
    let line = w.get('[data-testid="precheck-0"]')
    expect(line.text()).toContain('预检未过')
    expect(line.get('[data-testid="runner-missing-auths"]').text()).toContain('t24-a')
    expect(line.find('[data-testid="runner-project-missing"]').exists()).toBe(false)
    const login = line.get('[data-testid="runner-login-missing"]')
    expect(login.text()).toContain('t24-b')
    expect(login.text()).toContain('svc-a')
    expect(line.find('[data-testid="precheck-retry-0"]').exists()).toBe(true)
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()
    expect(w.text()).toContain('1 条预检未过')

    // 切到项目凭证:点名项目池缺的 t24-b;个人池缺什么不再显示;登记入口直达
    // 这个项目的「项目凭证」页签(第一批给的 ?tab=credentials 深链)
    await w.get('[data-testid="credential-source"]').setValue('project')
    await settled()
    line = w.get('[data-testid="precheck-0"]')
    expect(line.get('[data-testid="runner-project-missing"]').text()).toContain('t24-b')
    expect(line.find('[data-testid="runner-missing-auths"]').exists()).toBe(false)
    expect(line.get('[data-testid="runner-project-missing"] a.pc-fix').attributes('href'))
      .toBe('/projects/7/exec-configs?tab=credentials')
    expect(line.text()).not.toContain('预检通过')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it('默认方案自带的绑定与运行参数:没动右栏,预检与发起也照方案原值', async () => {
    // 此前 payloadOf 只展平自建方案,默认方案一律回 { schemeId, schemeName }:
    // 右栏照默认方案回填(显示 t24-a、2 次),没动右栏直接发起却按「不绑、
    // 跑 1 次」发出 —— 预检按方案原值判通过,发起 409(P1-03 的同类)
    assemblyCtl.schemes = [{
      ...SCHEMES[0]!,
      serviceBindings: { 'svc-a': { alias: 't24-a' } },
      options: { n_runs: 2, parallel: 3 },
    }]
    // 方案桩持续给这一份(此前启动前还会再取一次核对,第四份评审 P2-01;
    // 第五份评审起由后端按版本判定,不再重取;桩留着不碍事)
    vi.mocked(listRunSchemes).mockResolvedValue(assemblyCtl.schemes)
    const w = await mountAndQueue('sc-1', (it) => pc(it?.schemeId ?? 'default',
      it?.serviceBindings?.['svc-a']?.alias === 't24-a' ? {} : { schemeValid: false }))
    expect(precheckRun).toHaveBeenLastCalledWith([{
      scenarioId: 'sc-1', schemeId: 'default',
      serviceBindings: { 'svc-a': { alias: 't24-a' } }, credentialSource: 'personal',
    }])
    // 右栏显示的就是方案原值;没动过,不标「已定制」
    expect((w.get('[data-testid="binding-alias"]').element as HTMLSelectElement).value).toBe('t24-a')
    expect((w.get('[data-testid="n-runs"]').element as HTMLInputElement).value).toBe('2')
    expect(w.find('.queue-custom').exists()).toBe(false)

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    const first = vi.mocked(runScenario).mock.calls[0]![0]
    expect(first.serviceBindings).toEqual({ 'svc-a': { alias: 't24-a' } })
    expect(first.runOptions).toEqual(expect.objectContaining({ n_runs: 2, parallel: 3 }))
    w.unmount()
  })

  it('方案自带的绑定失效(别名已删):点名是方案里的、落点给方案工作台;右栏临时改绑即可发起', async () => {
    assemblyCtl.schemes = [{ ...SCHEMES[0]!, serviceBindings: { 'svc-a': { alias: 't24-gone' } } }]
    vi.mocked(listRunSchemes).mockResolvedValueOnce(assemblyCtl.schemes)
    const w = await mountAndQueue('sc-1', (it) => pc(it?.schemeId ?? 'default',
      it?.serviceBindings?.['svc-a']?.alias === 't24-gone'
        ? { schemeValid: false, contextError: {
          code: 'binding_alias_unknown', message: "别名 't24-gone' 不存在",
          service: 'svc-a', alias: 't24-gone' } }
        : {}))
    const line = w.get('[data-testid="precheck-0"]')
    const err = line.get('[data-testid="runner-context-error"]')
    expect(err.text()).toContain("别名 't24-gone' 不存在")
    expect(err.text()).toContain('方案里的绑定已失效')
    expect(err.text()).toContain('方案工作台')
    expect(line.get('a.pc-fix').attributes('href')).toBe('/scenarios/sc-1/schemes?scheme=default')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()

    // 右栏改回「用服务键本身」→ 写回队列条 → 预检入参的绑定清空 → 通过
    await w.get('[data-testid="binding-alias"]').setValue('')
    await settled()
    expect(precheckRun).toHaveBeenLastCalledWith([{
      scenarioId: 'sc-1', schemeId: 'default', serviceBindings: {}, credentialSource: 'personal',
    }])
    expect(w.find('[data-testid="runner-context-error"]').exists()).toBe(false)
    expect(w.text()).toContain('预检通过')
    w.unmount()
  })

  it('其余两类上下文错误:组合缺失 → 方案工作台;项目凭证用不了 → 指回右栏', async () => {
    const w = await mountAndQueue('sc-1', (it) => pc(it?.schemeId ?? 'default',
      it?.credentialSource === 'project'
        ? { schemeValid: false, contextError: { code: 'credential_source_invalid', message: '项目凭证只能用于你所在普通项目的场景' } }
        : { schemeValid: false, contextError: { code: 'identity_combo_missing', message: 'combo 12 gone', comboId: 12 } }))
    let line = w.get('[data-testid="precheck-0"]')
    expect(line.get('[data-testid="runner-context-error"]').text()).toContain('账户组合已不存在')
    expect(line.get('a.pc-fix').attributes('href')).toBe('/scenarios/sc-1/schemes')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()

    await w.get('[data-testid="credential-source"]').setValue('project')
    await settled()
    line = w.get('[data-testid="precheck-0"]')
    const err = line.get('[data-testid="runner-context-error"]')
    expect(err.text()).toContain('项目凭证用不了')
    expect(err.text()).toContain('改回「个人凭证」')
    expect(err.text()).toContain('发起会被同样拒绝')
    expect(line.find('a.pc-fix[href]').exists()).toBe(false)   // 在右栏能改的不跳走
    w.unmount()
  })

  it('地址未落点:未过、不可发起;文案说清发起会被拦与怎么修,去处按方案类型分', async () => {
    // 2026-12-16 第五份评审起是未过(此前是挂在「预检通过」下面的提示、
    // 仍可发起,发起却被派发硬门 409 address_missing 拒)。旧文案还写着
    // 「现场填 URL 即可」—— 右栏早已不能填 URL(地址由部署表按标签给出)
    const w = await mountAndQueue('sc-1', () => pc('default', {
      schemeValid: false, unboundServices: ['svc-a'],
    }))
    const line = w.get('[data-testid="runner-unbound"]')
    expect(line.text()).toContain('svc-a')
    expect(line.text()).toContain('发起会被拦(409')
    expect(line.text()).toContain('身份条目')
    expect(line.text()).not.toContain('现场填 URL')
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检未过')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()
    // 未过的行带「重新预检」:在别处补完部署,回来点它重检(没有 href 的那个键)
    expect(w.get('[data-testid="precheck-0"]').get('[data-testid="precheck-retry-0"]').text())
      .toBe('重新预检')
    // 默认方案:右栏能临时换绑,去处指右栏,不给跳走链接
    expect(line.text()).toContain('在右栏「用户与服务」')
    expect(line.find('a.pc-fix').exists()).toBe(false)

    // 自建方案:右栏对它是只读摘要,去处指方案工作台(直达这个方案)
    await w.get('[data-testid="queue-item-0"] [data-testid="queue-scheme"]').setValue('s-custom')
    await settled()
    const ro = w.get('[data-testid="runner-unbound"]')
    expect(ro.text()).toContain('自建方案的绑定只读')
    expect(ro.get('a.pc-fix').attributes('href')).toBe('/scenarios/sc-1/schemes?scheme=s-custom')
    w.unmount()
  })

  // ── 2026-12-16 第五份评审:三态(通过 / 未过 / 没完成)+ 重新预检 ──
  it('部署地址查表失败(checkError):预检没完成,不是地址缺失;重新预检后通过', async () => {
    let fail = true
    const w = await mountAndQueue('sc-1', () => pc('default', fail
      ? { schemeValid: false, checkError: { code: 'address_lookup_failed', message: '部署地址查询失败,预检没有完成;稍后重新预检' } }
      : {}))
    const line = w.get('[data-testid="precheck-0"]')
    expect(line.text()).toContain('预检没完成')
    expect(line.text()).toContain('部署地址查询失败')
    expect(line.find('[data-testid="runner-unbound"]').exists()).toBe(false)   // 不说成缺地址
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()
    expect(w.text()).toContain('1 条预检没完成')
    expect(w.text()).not.toContain('条预检未过')

    // 在别处修不了什么 —— 服务恢复后点「重新预检」
    fail = false
    const before = vi.mocked(precheckRun).mock.calls.length
    await line.get('[data-testid="precheck-retry-0"]').trigger('click')
    await settled()
    expect(vi.mocked(precheckRun).mock.calls.length).toBe(before + 1)
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检通过')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('阻断的条在别处修好后点「重新预检」:结论重算,启动键恢复', async () => {
    // 预检的去重指纹没变(入参相同),所以不能只是「同步预检」—— 必须重发
    let deployed = false
    const w = await mountAndQueue('sc-1', () => pc('default', deployed
      ? {} : { schemeValid: false, unboundServices: ['svc-a'] }))
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()

    deployed = true                                   // 在「服务注册」补了部署地址
    const before = vi.mocked(precheckRun).mock.calls.length
    await w.get('[data-testid="precheck-retry-0"]').trigger('click')
    await settled()
    expect(vi.mocked(precheckRun).mock.calls.length).toBe(before + 1)
    expect(w.find('[data-testid="runner-unbound"]').exists()).toBe(false)
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检通过')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('标签混拼:未过,去「服务注册」统一标签;其余检查没做的清单不显示', async () => {
    const w = await mountAndQueue('sc-1', () => pc('default', {
      schemeValid: false, envMixed: true, missingAuths: [],
    }))
    const line = w.get('[data-testid="precheck-0"]')
    expect(line.text()).toContain('预检未过')
    const mixed = line.get('[data-testid="runner-env-mixed"]')
    expect(mixed.text()).toContain('混拼')
    expect(mixed.get('a.pc-fix').attributes('href')).toBe('/service-admin')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it('方案待修复:未过,去处是方案工作台的修复入口', async () => {
    const w = await mountAndQueue('sc-1', () => pc('default', {
      schemeValid: false, repairBlocked: true, repairReason: '绑定的账户组合已不存在',
    }))
    const line = w.get('[data-testid="precheck-0"]')
    expect(line.text()).toContain('方案待修复')
    expect(line.text()).toContain('绑定的账户组合已不存在')
    expect(line.get('a.pc-fix[href]').attributes('href')).toBe('/scenarios/sc-1/schemes?scheme=default')
    w.unmount()
  })

  it('数据集被删:未过,说清换一个方案就能跑', async () => {
    const w = await mountAndQueue('sc-1', () => pc('default', {
      schemeValid: false, deadDatasetIds: ['ds-gone'],
    }))
    const line = w.get('[data-testid="precheck-0"]')
    expect(line.text()).toContain('数据集 ds-gone 已删除')
    expect(line.text()).toContain('换一个方案就能跑')
    expect(line.find('[data-testid="precheck-retry-0"]').exists()).toBe(true)
    w.unmount()
  })

  // ── 执行器自己看硬门信号:逐个信号单独变,各自都要判未过(钉住清单)──
  // 新后端带着这些信号时 schemeValid 就是 false;这里一律给旧后端的软口径
  // (schemeValid=true),配着旧后端也不把这种条算成可跑 —— 发起本来就会被 409 拒
  it.each<[string, Partial<PrecheckResult>]>([
    ['地址未落点', { unboundServices: ['svc-a'] }],
    ['标签混拼', { envMixed: true }],
    ['标签不可解析', { envUnspecified: true }],
    ['个人池缺槽', { missingAuths: ['t24-a'] }],
    ['账户歧义', { ambiguousAuths: ['t24-a'] }],
    ['缺登录口', { loginMissing: [{ alias: 't24-a', system: 'svc-a', envId: 2 }] }],
    ['条目未圈定', { notCircled: ['t24-a'] }],
  ])('schemeValid=true 但带着「%s」:按未过处理,不可发起', async (_label, signal) => {
    const w = await mountAndQueue('sc-1', () => pc('default', signal))
    const line = w.get('[data-testid="precheck-0"]')
    expect(line.text()).toContain('预检未过')
    expect(line.text()).not.toContain('预检通过')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it.each<[string, Partial<PrecheckResult>]>([
    ['项目池缺槽', { projectMissingAuths: ['t24-b'] }],
    ['项目池歧义', { projectAmbiguousAuths: ['t24-c'] }],
  ])('schemeValid=true 但带着「%s」(选了项目凭证):按未过处理,不可发起', async (_label, signal) => {
    const w = await mountAndQueue('sc-1', (it) => pc('default',
      it?.credentialSource === 'project' ? signal : { projectMissingAuths: [] }))
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检通过')   // 个人来源:与它无关

    await w.get('[data-testid="credential-source"]').setValue('project')
    await settled()
    const line = w.get('[data-testid="precheck-0"]')
    expect(line.text()).toContain('预检未过')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it('按所选凭证池判:个人池缺槽、项目池齐备 → 切到项目凭证即通过(两份清单后端都报)', async () => {
    const w = await mountAndQueue('sc-1', () => pc('default',
      { missingAuths: ['t24-a'], projectMissingAuths: [] }))
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()   // 个人来源:缺 t24-a

    await w.get('[data-testid="credential-source"]').setValue('project')
    await settled()
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检通过')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('启动汇总把「预检没完成」与「预检未过」分开说', async () => {
    vi.spyOn(toast, 'warning').mockImplementation(() => 0)
    const w = await mountAndQueue('sc-1', (it) => (it?.scenarioId === 'sc-2'
      ? pc('default', { schemeValid: false, checkError: { code: 'address_lookup_failed', message: '部署地址查询失败' } })
      : pc(it?.schemeId ?? 'default')))                       // sc-1:通过
    await w.get('[data-testid="runner-add-btn-sc-2"]').trigger('click')
    await settled()
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    const said = vi.mocked(toast.warning).mock.calls
      .map((c) => (typeof c[0] === 'string' ? c[0] : c[0]?.message)).join('｜')
    expect(said).toContain('已发起 1 条')
    expect(said).toContain('1 条预检没完成')
    expect(said).not.toContain('预检未过')
    w.unmount()
  })
})

describe('Runner 发起后的去向(2026-12-15 真实走查多查出的一处)', () => {
  // 吐司承诺「N 条已留在队列,可修复后重发」,发起后却无条件跳批次页 ——
  // 队列在内存里,执行器组件一卸载就没了:部分发起成功时,留下的那条
  // 随跳转丢失;全部被拒时跳去一个空批次页。
  beforeEach(() => {
    setActivePinia(createPinia())
    useAuthStore().projects = [
      { id: 7, name: '示例项目', kind: 'normal', role: 'member' },
    ] as never
    vi.clearAllMocks()
    assemblyCtl.hold = null
    assemblyCtl.load = null
    assemblyCtl.schemes = null
    assemblyCtl.refs = null
    vi.mocked(runScenario).mockResolvedValue({ runId: 'r', executionId: 1 })
    // 方案桩回到缺省(clearAllMocks 不重置实现;用例里换过桩的不带进下一条)
    vi.mocked(listRunSchemes).mockResolvedValue(SCHEMES)
  })

  function routeOf(w: ReturnType<typeof mountRunner>): { path: string; query: Record<string, unknown> } {
    const r = (w.vm as unknown as { $router: Router }).$router.currentRoute.value
    return { path: r.path, query: { ...r.query } as Record<string, unknown> }
  }

  const toastText = (arg: string | { message: string }): string =>
    typeof arg === 'string' ? arg : arg.message

  it('部分发起失败:失败的留在队列、页面不跳走;修好重发全部发出去才跳批次页', async () => {
    const warn = vi.spyOn(toast, 'warning')
    const w = await mountAndQueue()                                   // A = sc-1
    await w.get('[data-testid="runner-add-btn-sc-2"]').trigger('click')   // B = sc-2
    await settled()
    expect(w.findAll('[data-testid^="queue-item-"]')).toHaveLength(2)

    // B 被派发硬门拒(409 address_missing):B 留在队列,页面不跳
    vi.mocked(runScenario)
      .mockResolvedValueOnce({ runId: 'r1', executionId: 1 })
      .mockRejectedValueOnce(new ApiError(409, 'address_missing', '以下服务未配置地址'))
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(w.findAll('[data-testid^="queue-item-"]')).toHaveLength(1)
    expect(w.get('[data-testid="queue-item-0"]').text()).toContain('sc-2')
    expect(routeOf(w).path).toBe('/')
    expect(warn).toHaveBeenCalledTimes(1)
    const said = toastText(warn.mock.calls[0]![0])
    expect(said).toContain('已留在队列,可修复后重发')
    expect(said).toContain('执行记录')              // 已发起的去哪看

    // 修好重发:全部发出去 → 照旧跳批次页
    vi.mocked(runScenario).mockResolvedValueOnce({ runId: 'r2', executionId: 2 })
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(routeOf(w)).toEqual({
      path: '/executions', query: { batch_id: expect.stringMatching(/^b-/) },
    })
    w.unmount()
  })

  it('全部被拒:条目都在、不跳去一个空批次页', async () => {
    const warn = vi.spyOn(toast, 'warning')
    const w = await mountAndQueue()
    vi.mocked(runScenario)
      .mockRejectedValue(new ApiError(409, 'address_missing', '以下服务未配置地址'))
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(w.findAll('[data-testid^="queue-item-"]')).toHaveLength(1)
    expect(routeOf(w).path).toBe('/')
    expect(toastText(warn.mock.calls[0]![0])).not.toContain('执行记录')   // 一条都没发出去
    w.unmount()
  })
})

describe('Runner 第三份评审(2026-12-16):清空的配置要能恢复、快速切回不串位', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    useAuthStore().projects = [
      { id: 7, name: '示例项目', kind: 'normal', role: 'member' },
    ] as never
    vi.clearAllMocks()
    assemblyCtl.hold = null
    assemblyCtl.load = null
    assemblyCtl.schemes = null
    assemblyCtl.refs = null
    vi.mocked(runScenario).mockResolvedValue({ runId: 'r', executionId: 1 })
    // 方案桩回到缺省(clearAllMocks 不重置实现;用例里换过桩的不带进下一条)
    vi.mocked(listRunSchemes).mockResolvedValue(SCHEMES)
  })

  const val = (w: ReturnType<typeof mountRunner>, id: string): string =>
    (w.get(`[data-testid="${id}"]`).element as HTMLInputElement | HTMLSelectElement).value

  it('P1-01 清空默认方案自带的配置后切走再切回:右栏恢复清空后的状态,与发起一致', async () => {
    // 默认方案自带:绑定 t24-a、2 次 × 3 并发
    const own: SchemeV2[] = [{
      ...SCHEMES[0]!, serviceBindings: { 'svc-a': { alias: 't24-a' } },
      options: { n_runs: 2, parallel: 3 },
    }]
    assemblyCtl.schemes = own
    vi.mocked(listRunSchemes).mockResolvedValue(own)
    const w = await mountAndQueue()                       // A = sc-1
    expect(val(w, 'binding-alias')).toBe('t24-a')
    expect(val(w, 'n-runs')).toBe('2')
    expect(val(w, 'parallel')).toBe('3')

    // 用户在右栏清掉:用服务键本身、改回 1 次 × 1 并发
    await w.get('[data-testid="binding-alias"]').setValue('')
    await w.get('[data-testid="n-runs"]').setValue(1)
    await w.get('[data-testid="parallel"]').setValue(1)
    await settled()

    // 切走(B)再切回(A):右栏恢复的是清空后的状态,不是方案原值
    await w.get('[data-testid="runner-add-btn-sc-2"]').trigger('click')
    await settled()
    await w.get('[data-testid="queue-item-0"]').trigger('click')
    await settled()
    expect(val(w, 'binding-alias')).toBe('')
    expect(val(w, 'n-runs')).toBe('1')
    expect(val(w, 'parallel')).toBe('1')
    // 清空后的状态与方案原值不同 → 「已定制」
    expect(w.get('[data-testid="queue-item-0"]').find('.queue-custom').exists()).toBe(true)

    // 再改一处别的参数后发起:发出的是「清空 + 这一处」,不是被错误恢复的
    // 方案原值(此前重新挂载时先铺方案原值、再按「非空才回填」覆盖,清空的
    // 绑定与改回 1 的参数被方案原值顶回来;再改任何一项,顶回来的值就写回队列)
    await w.get('[data-testid="step-to"]').setValue(0)
    await settled()
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    const first = vi.mocked(runScenario).mock.calls[0]![0]
    expect(first.serviceBindings).toBeUndefined()
    expect(first.runOptions).toEqual({ step_to: 0 })
    w.unmount()
  })

  it('P1-02 快速 A → B → A:B 的结果晚到也不落到 A 的右栏', async () => {
    const w = await mountAndQueue()                       // A 已装配完成
    expect(assemblyCtl.refs!.scenario.value).toMatchObject({ meta: { scenarioId: 'sc-1' } })
    let releaseB!: (ok: boolean) => void
    assemblyCtl.hold = new Promise<boolean>((r) => { releaseB = r })

    await w.get('[data-testid="runner-add-btn-sc-2"]').trigger('click')   // 选中 B:装配悬着
    await flushPromises()
    expect(w.text()).toContain('装配取数中')

    // B 没回来就切回 A,然后 B 的结果才到:必须作废。此前记着「A 已装配」而
    // 跳过重载,序号没有递增,B 的场景与方案照常落地 —— 选中 A,右栏却是 B
    await w.get('[data-testid="queue-item-0"]').trigger('click')
    await settled()
    releaseB(true)
    await settled()
    expect(assemblyCtl.refs!.scenario.value).toMatchObject({ meta: { scenarioId: 'sc-1' } })
    // 右栏立刻是 A 的:不停在「装配取数中」,面板在
    expect(assemblyCtl.refs!.loading.value).toBe(false)
    expect(w.text()).not.toContain('装配取数中')
    expect(w.find('[data-testid="run-preview-open"]').exists()).toBe(true)

    // 在 A 的右栏改动,写回的是 A 这一条
    await w.get('[data-testid="credential-source"]').setValue('project')
    await settled()
    expect(w.get('[data-testid="queue-item-0"]').find('.queue-custom').exists()).toBe(true)
    expect(w.get('[data-testid="queue-item-1"]').find('.queue-custom').exists()).toBe(false)
    w.unmount()
  })

  it('「已定制」按取值判定:右栏改了又改回方案原值 → 不再标「已定制」', async () => {
    // 载荷改存完整状态后,动过右栏的条目都带着这几个键;按「带没带键」判
    // 就会把改回原值的条目也标成定制
    const own: SchemeV2[] = [{ ...SCHEMES[0]!, options: { n_runs: 2, parallel: 1 } }]
    assemblyCtl.schemes = own
    vi.mocked(listRunSchemes).mockResolvedValue(own)
    const w = await mountAndQueue()
    const chip = () => w.get('[data-testid="queue-item-0"]').find('.queue-custom').exists()
    expect(chip()).toBe(false)

    await w.get('[data-testid="n-runs"]').setValue(3)
    await settled()
    expect(chip()).toBe(true)

    await w.get('[data-testid="n-runs"]').setValue(2)          // 改回方案原值
    await settled()
    expect(chip()).toBe(false)
    // 发起照常带方案原值的 2 次
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(launched()[0]![3]).toEqual({ n_runs: 2 })
    w.unmount()
  })
})

describe('Runner 预检没应答的条(2026-12-16 第四份评审 P2-02)', () => {
  // 文案此前写「预检服务不可达 ≠ 不可跑,发起不拦」,行为却是:没有预检
  // 结论的条不计入可跑、不会被发起,只有这一条时启动键就是禁用的。行为
  // 保留(保守),文案改成如实的,并给单条「重新预检」入口。
  beforeEach(() => {
    setActivePinia(createPinia())
    useAuthStore().projects = [
      { id: 7, name: '示例项目', kind: 'normal', role: 'member' },
    ] as never
    vi.clearAllMocks()
    assemblyCtl.hold = null
    assemblyCtl.load = null
    assemblyCtl.schemes = null
    assemblyCtl.refs = null
    vi.mocked(runScenario).mockResolvedValue({ runId: 'r', executionId: 1 })
    // 方案桩回到缺省(clearAllMocks 不重置实现;用例里换过桩的不带进下一条)
    vi.mocked(listRunSchemes).mockResolvedValue(SCHEMES)
  })

  const toastText = (arg: string | { message: string }): string =>
    typeof arg === 'string' ? arg : arg.message

  it('文案如实:没预检结论不会发起;「重新预检」点了、通过了,启动键才可用', async () => {
    const w = await mountWithPicker()
    // 入队那一次预检就没应答(mountWithPicker 铺的是「通过」的桩,这里盖掉)
    vi.mocked(precheckRun).mockRejectedValue(new Error('network down'))
    await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
    await settled()
    const line = w.get('[data-testid="precheck-0"]').text()
    expect(line).toContain('未预检')
    expect(line).not.toContain('发起不拦')
    expect(line).not.toContain('≠ 不可跑')
    // 行为没变:不算可跑,启动键禁用
    expect(w.get('[data-testid="runner-launch"]').text()).toContain('启动可跑的 0 条')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()

    vi.mocked(precheckRun).mockImplementation(async ([it]) => [pc(it?.schemeId ?? 'default')])
    await w.get('[data-testid="precheck-retry-0"]').trigger('click')
    await settled()
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检通过')
    expect(w.get('[data-testid="runner-launch"]').text()).toContain('启动可跑的 1 条')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeUndefined()
    w.unmount()
  })

  it('启动汇总不把「没预检」说成「方案跑不了」', async () => {
    const warn = vi.spyOn(toast, 'warning').mockImplementation(() => 0)   // toast.warning 返回吐司 id(number)
    const w = await mountAndQueue()                                   // A:预检通过
    vi.mocked(precheckRun).mockRejectedValueOnce(new Error('network down'))
    await w.get('[data-testid="runner-add-btn-sc-2"]').trigger('click')   // B:没应答
    await settled()

    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(launched().map((x) => x[0])).toEqual(['sc-1'])
    expect(w.get('[data-testid="queue-item-0"]').text()).toContain('sc-2')
    expect(warn).toHaveBeenCalledTimes(1)
    const said = toastText(warn.mock.calls[0]![0])
    expect(said).toContain('1 条还没预检')
    expect(said).not.toContain('方案跑不了')
    w.unmount()
  })
})
