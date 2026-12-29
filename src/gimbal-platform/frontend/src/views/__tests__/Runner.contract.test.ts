/**
 * Runner · 新版交互契约的证据链(改造计划 S05;台账 §3.196)。
 *
 * - 开关关着(缺省):预检不带标记、发起不带证据 —— 与此前逐字节相同(收敛稿:
 *   只有整条交互链都支持新规则才开放入口;S06～S08 接完再开);
 * - 开关开着:预检带 execConfigContract="v2",发起带条上最近一次预检回包的
 *   scenarioRevision + inputCredential(与 expectedResourceVersion 同一条链:
 *   后端拿它逐项复核「预检时看的是不是这一份输入」);
 * - 409 precheck_input_changed:与 run_resources_changed 同款 —— 后端在副作用
 *   之前拒的,按最新内容重跑预检、条留在队列,不说成「预检未过」、不计失败,
 *   汇总里单说「预检之后输入有变化」。
 *
 * 装配与 Runner.repair-return 同一套(真右栏面板,只桩生效预览弹窗)。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { enableAutoUnmount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import type { Ref } from 'vue'
import { precheckRun, runScenario } from '@/api/scenario-composer'
import type { PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import { ApiError } from '@/api/httpError'
import { useAuthStore } from '@/stores/auth'
import { toast } from '@/utils/toast'
import { execContract } from '@/utils/exec-contract'
import { mountAndQueue, settled, pc } from '@/test-utils/runner'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

const SCHEMES = vi.hoisted((): SchemeV2[] => [
  {
    schemeId: 'default', name: '默认', isDefault: true,
    dataSetSelection: [], injectionEntryIds: [], serviceBindings: {}, options: {},
  },
])

vi.mock('@/api/scenario-composer', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/scenario-composer')>()
  return {
    ...orig,
    listScenarioOptions: vi.fn().mockResolvedValue({
      items: [{ scenarioId: 'sc-1', name: '场景一', visibility: 'private' }],
      total: 1,
    }),
    listRunSchemes: vi.fn().mockResolvedValue(SCHEMES),
    precheckRun: vi.fn(),
    runScenario: vi.fn().mockResolvedValue({ runId: 'r', executionId: 1 }),
  }
})

vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: vi.fn().mockResolvedValue([]),
}))

vi.mock('@/api/service-aliases', () => ({
  listAllAliases: vi.fn().mockResolvedValue([]),
}))

vi.mock('@/api/environments', () => ({
  listEnvironments: vi.fn().mockResolvedValue([{ id: 1, name: 'SIT' }]),
}))

vi.mock('@/composables/useRunAssembly', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/composables/useRunAssembly')>()
  const { ref } = await import('vue')
  return {
    ...orig,
    useRunAssembly: (sid: Ref<string | null>) => {
      const scenario = ref<Record<string, unknown> | null>(null)
      const schemes = ref<SchemeV2[]>([])
      const loading = ref(false)
      const loadError = ref('')
      const load = vi.fn(async () => {
        loading.value = true
        await Promise.resolve()
        scenario.value = { meta: { scenarioId: sid.value, name: '场景' }, projectId: 7, stepCount: 2 }
        schemes.value = SCHEMES
        loading.value = false
      })
      const invalidate = vi.fn(() => {
        loading.value = false
        loadError.value = ''
      })
      return {
        load, invalidate, loading, loadError, scenario, schemes,
        draft: ref({ definition: { config: { participants: [] } } }),
        dataSets: ref([]), registry: ref({ entries: [] }),
        serviceRows: ref([{ service: 'svc-a', declaredUrl: null }]),
        stepNames: ref(['登录', '下单']), surface: { deadIds: ref([]) },
      }
    },
  }
})

enableAutoUnmount(afterEach)

const ISSUED = { scenarioRevision: 2, inputCredential: 'eyJ1aWQiOjd9.a-signature' }
/** 预检桩:v2 预检的回包 —— 默认方案那条带签发的凭据与场景版本,另带资源版本 */
const issued = (it: { schemeId?: string } | undefined): PrecheckResult =>
  pc({ ...(it?.schemeId === 'default' ? ISSUED : {}), resourceVersion: '4.1/-' })
const prechecks = () => vi.mocked(precheckRun).mock.calls.length
const lastPrecheckItem = () => {
  const calls = vi.mocked(precheckRun).mock.calls
  return calls[calls.length - 1]?.[0][0] as unknown as Record<string, unknown>
}
const lastRun = () => {
  const calls = vi.mocked(runScenario).mock.calls
  return calls[calls.length - 1]?.[0] as unknown as Record<string, unknown>
}
const summary = () => [
  ...vi.mocked(toast.warning).mock.calls,
  ...vi.mocked(toast.success).mock.calls,
].map((c) => JSON.stringify(c)).join(' | ')

async function launchRejectedOnce(
  w: Awaited<ReturnType<typeof mountAndQueue>>, e: ApiError,
): Promise<void> {
  vi.mocked(runScenario).mockRejectedValueOnce(e)
  await w.get('[data-testid="runner-launch"]').trigger('click')
  await settled()
}

describe('Runner · 新版交互契约的证据链(改造计划 S05)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    useAuthStore().projects = [
      { id: 7, name: '示例项目', kind: 'normal', role: 'member' },
    ] as never
    vi.mocked(precheckRun).mockReset()
    vi.mocked(runScenario).mockReset().mockResolvedValue({ runId: 'r', executionId: 1 })
    vi.mocked(toast.warning).mockClear()
    vi.mocked(toast.success).mockClear()
  })

  afterEach(() => {
    execContract.enabled = false
  })

  it('开关缺省关着:预检不带标记、发起不带证据 —— 旧客户端的形状逐字节不变', async () => {
    const w = await mountAndQueue('sc-1', issued)
    expect(execContract.enabled).toBe(false)
    expect(lastPrecheckItem()).not.toHaveProperty('execConfigContract')
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRun()).toMatchObject({ expectedResourceVersion: '4.1/-' })
    expect(lastRun()).not.toHaveProperty('execConfigContract')
    expect(lastRun()).not.toHaveProperty('expectedScenarioRevision')
    expect(lastRun()).not.toHaveProperty('inputCredential')
    w.unmount()
  })

  it('开关开着:预检带 execConfigContract="v2";发起带条上预检回包的场景版本与输入凭据(两样一起)', async () => {
    execContract.enabled = true
    const w = await mountAndQueue('sc-1', issued)
    expect(lastPrecheckItem()).toMatchObject({ execConfigContract: 'v2' })
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRun()).toMatchObject({
      execConfigContract: 'v2',
      expectedScenarioRevision: 2,
      inputCredential: ISSUED.inputCredential,
      expectedResourceVersion: '4.1/-',
    })
    w.unmount()
  })

  it('开关开着但回包没有凭据(旧后端 / 上下文取不到):标记照带、证据不带 —— 后端 422 点名缺证据,不悄悄按旧规则发', async () => {
    execContract.enabled = true
    const w = await mountAndQueue('sc-1', (it) => pc(it?.schemeId ?? 'default'))
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRun()).toMatchObject({ execConfigContract: 'v2' })
    expect(lastRun()).not.toHaveProperty('inputCredential')
    w.unmount()
  })

  it('409 precheck_input_changed:不说成「预检未过」、不计失败,按最新内容重检后留在队列,汇总单说输入有变化', async () => {
    execContract.enabled = true
    const w = await mountAndQueue('sc-1', issued)
    const count = prechecks()
    await launchRejectedOnce(w, new ApiError(
      409, 'precheck_input_changed', '预检之后已变化: 场景版本;请重新预检后再运行',
      { changed: ['scenarioRevision'] }))
    expect(prechecks(), '被拒后按最新内容重跑预检').toBe(count + 1)
    const text = summary()
    expect(text).not.toContain('预检未过')
    expect(text).not.toContain('条失败')
    expect(text).toContain('预检之后输入有变化')
    expect(text).toContain('0/1 条已发起')
    expect(w.find('[data-testid="runner-launch"]').exists()).toBe(true)
    w.unmount()
  })
})
