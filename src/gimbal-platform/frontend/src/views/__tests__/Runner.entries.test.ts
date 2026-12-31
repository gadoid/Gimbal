/**
 * Runner · 新入口按项目开放(改造计划 S15;台账 §3.206)。
 *
 * 执行器的队列可以跨项目:每一条按**自己所属项目**的新入口开放状态(选择器清单的
 * projectId → 那个项目的 context.entries)决定预检 / 发起带不带契约标记与证据。
 * - 本项目 v2 开着:预检带 execConfigContract="v2",发起带条上预检回包的证据两样;
 * - 本项目 v2 关着:预检不带标记、发起不带证据 —— 兜底开关开着也不带(按项目);
 * - 清单里没有 projectId(旧后端)/ 读不到 context:按兜底(部署缺省关)。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { enableAutoUnmount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import type { Ref } from 'vue'
import { precheckRun, runScenario } from '@/api/scenario-composer'
import type { PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import { getProjectContext } from '@/api/projects'
import { useAuthStore } from '@/stores/auth'
import { execContract, type ProjectEntries } from '@/utils/exec-contract'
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
/** 用例里换:清单条目带不带 projectId、那个项目的 entries 是什么 */
const world = vi.hoisted(() => ({
  projectId: 7 as number | null,
  entries: { contractV2: true, schemeBatch: true, schemeEdit: true } as ProjectEntries,
}))

vi.mock('@/api/scenario-composer', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/scenario-composer')>()
  return {
    ...orig,
    listScenarioOptions: vi.fn(async () => ({
      items: [{ scenarioId: 'sc-1', name: '场景一', visibility: 'private',
        ...(world.projectId != null ? { projectId: world.projectId } : {}) }],
      total: 1,
    })),
    listRunSchemes: vi.fn().mockResolvedValue(SCHEMES),
    precheckRun: vi.fn(),
    runScenario: vi.fn().mockResolvedValue({ runId: 'r', executionId: 1 }),
  }
})

vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: vi.fn().mockResolvedValue([]),
  listProjectExecConfigs: vi.fn().mockResolvedValue([]),
}))
vi.mock('@/api/service-aliases', () => ({ listAllAliases: vi.fn().mockResolvedValue([]) }))
vi.mock('@/api/environments', () => ({ listEnvironments: vi.fn().mockResolvedValue([{ id: 1, name: 'SIT' }]) }))
vi.mock('@/api/projects', () => ({
  getProjectContext: vi.fn(async (id: number) => (
    { id, uid: `pc-${id}`, kind: 'normal', name: `项目 ${id}`, isDefault: false, status: 'active',
      effectivePermissions: {}, capabilities: { execution: true },
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
      entries: world.entries })),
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
        scenario.value = { meta: { scenarioId: sid.value, name: '场景' }, projectId: world.projectId, stepCount: 2 }
        schemes.value = SCHEMES
        loading.value = false
      })
      return {
        load, invalidate: vi.fn(), loading, loadError, scenario, schemes,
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
const issued = (it: { schemeId?: string } | undefined): PrecheckResult =>
  pc({ ...(it?.schemeId === 'default' ? ISSUED : {}), resourceVersion: '4.1/-' })
const lastPrecheckItem = () => {
  const calls = vi.mocked(precheckRun).mock.calls
  return calls[calls.length - 1]?.[0][0] as unknown as Record<string, unknown>
}
const lastRun = () => {
  const calls = vi.mocked(runScenario).mock.calls
  return calls[calls.length - 1]?.[0] as unknown as Record<string, unknown>
}
const OPEN: ProjectEntries = { contractV2: true, schemeBatch: true, schemeEdit: true }
const CLOSED: ProjectEntries = { contractV2: false, schemeBatch: false, schemeEdit: true }

describe('Runner · 新入口按项目开放(改造计划 S15)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    useAuthStore().projects = [{ id: 7, name: '示例项目', kind: 'normal', role: 'member' }] as never
    vi.mocked(precheckRun).mockReset()
    vi.mocked(runScenario).mockReset().mockResolvedValue({ runId: 'r', executionId: 1 })
    vi.mocked(getProjectContext).mockClear()
    world.projectId = 7
    world.entries = OPEN
  })
  afterEach(() => { execContract.enabled = false })

  it('本项目 v2 开着:入队先取那个项目的 context,预检带标记、发起带证据两样', async () => {
    const w = await mountAndQueue('sc-1', issued)
    expect(getProjectContext).toHaveBeenCalledWith(7)
    expect(lastPrecheckItem()).toMatchObject({ execConfigContract: 'v2' })
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRun()).toMatchObject({
      execConfigContract: 'v2', expectedScenarioRevision: 2, inputCredential: ISSUED.inputCredential,
    })
    w.unmount()
  })

  it('本项目 v2 关着:预检不带标记、发起不带证据 —— 兜底开关开着也不带(按项目,不是按部署)', async () => {
    execContract.enabled = true
    world.entries = CLOSED
    const w = await mountAndQueue('sc-1', issued)
    expect(getProjectContext).toHaveBeenCalledWith(7)
    expect(lastPrecheckItem()).not.toHaveProperty('execConfigContract')
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await settled()
    expect(lastRun()).not.toHaveProperty('execConfigContract')
    expect(lastRun()).not.toHaveProperty('inputCredential')
    w.unmount()
  })

  it('清单里没有 projectId(旧后端):不取 context,按兜底开关(部署缺省关)', async () => {
    world.projectId = null
    const w = await mountAndQueue('sc-1', issued)
    expect(getProjectContext).not.toHaveBeenCalled()
    expect(lastPrecheckItem()).not.toHaveProperty('execConfigContract')
    w.unmount()
  })
})
