/**
 * Runner.vue 启动条的执行配置(改造计划 S06;台账 §3.197)— 初值 = 选中条所属项目的
 * 工作选择(stores/project,按用户 + 项目记在本标签页;这里只读它)。
 *
 * 在启动条里改选是本批的临时改选(不写回),改选过给「恢复」;选中条换到别的项目
 * 时本批的改选作废、改按那个项目的工作选择。预检随同一个值下发(换值整队重跑,
 * 既有纪律)。选项:我的配置 5(商户B视角)/ 8(审计视角)。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { precheckRun } from '@/api/scenario-composer'
import type { PrecheckItem } from '@/api/scenario-composer'
import { getProjectContext } from '@/api/projects'
import { useProjectStore } from '@/stores/project'
import { mountAndQueueStubbedPanel, mountRunner, pc, settled } from '@/test-utils/runner'

/** 装配体桩的场景 ref(用例里换它所属的项目);vi.mock 的工厂在导入期跑,经它交出来 */
const holder = vi.hoisted(() => ({ scenario: null as unknown }))

vi.mock('@/api/scenario-composer', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/scenario-composer')>()
  return {
    ...orig,
    listScenarioOptions: vi.fn().mockResolvedValue({
      items: [{ scenarioId: 'sc-1', name: '场景一', visibility: 'private' }],
      total: 1,
    }),
    listRunSchemes: vi.fn().mockResolvedValue([
      { schemeId: 'default', name: '默认', isDefault: true, dataSetSelection: [],
        injectionEntryIds: [], serviceBindings: {}, options: {} },
    ]),
    precheckRun: vi.fn(),
    runScenario: vi.fn().mockResolvedValue({ runId: 'r', executionId: 1 }),
  }
})

vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: vi.fn().mockResolvedValue([
    { id: 5, name: '商户B视角', isDefault: true, revision: 1, systems: [] },
    { id: 8, name: '审计视角', isDefault: false, revision: 1, systems: [] },
  ]),
  listProjectExecConfigs: vi.fn().mockResolvedValue([]),
}))

vi.mock('@/api/projects', () => ({
  getProjectContext: vi.fn(async (id: number) => (
    { id, uid: `pc-${id}`, kind: 'normal', name: `项目 ${id}`, isDefault: false, status: 'active',
      effectivePermissions: {}, capabilities: { execution: true },
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null } })),
}))

vi.mock('@/composables/useRunAssembly', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/composables/useRunAssembly')>()
  const { ref } = await import('vue')
  const scenario = ref<{ projectId?: number | null } | null>({ projectId: 7 })
  holder.scenario = scenario
  return {
    ...orig,
    useRunAssembly: () => ({
      load: vi.fn().mockResolvedValue(undefined),
      loading: ref(false), loadError: ref(''),
      scenario, schemes: ref([]), dataSets: ref([]),
      registry: ref({ entries: [] }), serviceRows: ref([]),
      stepNames: ref([]), surface: { deadIds: ref([]) },
    }),
  }
})

const pickerValue = (w: ReturnType<typeof mountRunner>) =>
  (w.find('[data-testid="runner-exec-config"]').element as HTMLSelectElement).value
const lastPrecheck = (): PrecheckItem | undefined =>
  vi.mocked(precheckRun).mock.calls.at(-1)?.[0][0]

beforeEach(() => {
  setActivePinia(createPinia())
  ;(holder.scenario as { value: unknown }).value = { projectId: 7 }
  vi.mocked(precheckRun).mockImplementation(async ([it]) => [pc(it?.schemeId ?? 'default')])
})

describe('Runner — 启动条的初值 = 选中条所属项目的工作选择(改造计划 S06)', () => {
  it('工作选择是某一套:启动条起初就是它,预检入参带那一套;没改选不出「恢复」', async () => {
    useProjectStore().setWorkingChoice(7, '5')
    const w = await mountAndQueueStubbedPanel()
    await settled()
    expect(pickerValue(w)).toBe('5')
    expect(lastPrecheck()?.execConfigId).toBe(5)
    expect(w.find('[data-testid="runner-exec-config-restore"]').exists()).toBe(false)
    w.unmount()
  })

  it('改选 → 出「恢复」,预检按新值重跑;工作选择没被写回;点「恢复」回到工作选择', async () => {
    useProjectStore().setWorkingChoice(7, '5')
    const w = await mountAndQueueStubbedPanel()
    await settled()
    await w.find('[data-testid="runner-exec-config"]').setValue('8')
    await settled()
    expect(pickerValue(w)).toBe('8')
    expect(lastPrecheck()?.execConfigId).toBe(8)
    const restore = w.find('[data-testid="runner-exec-config-restore"]')
    expect(restore.exists()).toBe(true)
    expect(useProjectStore().workingChoiceOf(7), '不写回工作选择').toBe('5')
    await restore.trigger('click')
    await settled()
    expect(pickerValue(w)).toBe('5')
    expect(lastPrecheck()?.execConfigId).toBe(5)
    expect(w.find('[data-testid="runner-exec-config-restore"]').exists()).toBe(false)
    w.unmount()
  })

  it('改选后选回与工作选择相同的值 = 没改选,「恢复」收回', async () => {
    useProjectStore().setWorkingChoice(7, '5')
    const w = await mountAndQueueStubbedPanel()
    await settled()
    await w.find('[data-testid="runner-exec-config"]').setValue('8')
    await settled()
    expect(w.find('[data-testid="runner-exec-config-restore"]').exists()).toBe(true)
    await w.find('[data-testid="runner-exec-config"]').setValue('5')
    await settled()
    expect(pickerValue(w)).toBe('5')
    expect(w.find('[data-testid="runner-exec-config-restore"]').exists()).toBe(false)
    expect(lastPrecheck()?.execConfigId).toBe(5)
    w.unmount()
  })

  it('授权前改选、授权落地后读到的工作选择正是那一套(工作选择追平)→ 不算改选,「恢复」收回', async () => {
    let release!: (v: unknown) => void
    vi.mocked(getProjectContext).mockReturnValueOnce(new Promise((r) => { release = r }) as never)
    useProjectStore().setWorkingChoice(7, '8')   // 授权前只记在内存里,workingChoiceOf 读不到
    const w = await mountAndQueueStubbedPanel()
    await settled()
    expect(pickerValue(w), '授权前 = 跟随').toBe('')
    await w.find('[data-testid="runner-exec-config"]').setValue('8')
    await settled()
    expect(w.find('[data-testid="runner-exec-config-restore"]').exists()).toBe(true)
    release({ id: 7, uid: 'pc-7', kind: 'normal', name: '项目 7', isDefault: false, status: 'active',
      effectivePermissions: {}, capabilities: { execution: true },
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null } })
    await settled()
    expect(pickerValue(w)).toBe('8')
    expect(w.find('[data-testid="runner-exec-config-restore"]').exists()).toBe(false)
    expect(lastPrecheck()?.execConfigId).toBe(8)
    w.unmount()
  })

  it('选中条换到别的项目:本批的改选作废,改按那个项目的工作选择(那个项目的授权请求发出后才读得到)', async () => {
    useProjectStore().setWorkingChoice(7, '5')
    useProjectStore().setWorkingChoice(8, '3')
    const w = await mountAndQueueStubbedPanel()
    await settled()
    await w.find('[data-testid="runner-exec-config"]').setValue('8')
    await settled()
    expect(w.find('[data-testid="runner-exec-config-restore"]').exists()).toBe(true)
    ;(holder.scenario as { value: unknown }).value = { projectId: 8 }
    await settled()
    expect(pickerValue(w), '3 不在清单里,选择器按值留着(占位「不在清单里」)').toBe('3')
    expect(w.find('[data-testid="runner-exec-config-restore"]').exists()).toBe(false)
    expect(lastPrecheck()?.execConfigId).toBe(3)
    expect(useProjectStore().workingChoiceOf(7)).toBe('5')
    w.unmount()
  })

  it('授权前读不到工作选择 = 跟随(默认链):入队、预检、恢复键都不受影响', async () => {
    const w = await mountAndQueueStubbedPanel()
    await settled()
    expect(pickerValue(w)).toBe('')
    expect(lastPrecheck()?.execConfigId).toBeUndefined()
    expect(w.find('[data-testid="runner-exec-config-restore"]').exists()).toBe(false)
    w.unmount()
  })
})
