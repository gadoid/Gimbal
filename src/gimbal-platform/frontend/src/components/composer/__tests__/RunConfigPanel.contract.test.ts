/**
 * RunConfigPanel · 新版交互契约(改造计划 S05 后端 / S08 接入;台账 §3.199)。
 *
 * 运行弹窗的预检与发起:开关缺省关 —— 预检入参、确认载荷、生效预览入参都不带
 * `execConfigContract`、不带证据,与此前逐字节同形;开关开 —— 预检入参与生效预览
 * 带标记,确认载荷带标记 + 预检回包的证据两样(expectedScenarioRevision +
 * inputCredential,与 expectedResourceVersion 同一条链);回包没有凭据 = 不带证据
 * (后端 422 点名,不悄悄按旧规则发);发起被后端判 409 precheck_input_changed ——
 * 旧的「通过」作废,按当前入参重跑预检(与 run_resources_changed 同一套处置)。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { computed, defineComponent, h } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import RunConfigPanel from '@/components/composer/RunConfigPanel.vue'
import { provideExecEntries } from '@/composables/useExecEntries'
import type { PrecheckItem, PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import type { ExecConfigRow } from '@/api/execConfigs'
import type { ServiceAliasRow } from '@/api/service-aliases'
import { execContract, type ProjectEntries } from '@/utils/exec-contract'

const listAllAliasesMock = vi.hoisted(() => vi.fn())
const precheckRunMock = vi.hoisted(() => vi.fn())
const listExecConfigsMock = vi.hoisted(() => vi.fn())
const listProjectExecConfigsMock = vi.hoisted(() => vi.fn())
vi.mock('@/api/service-aliases', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/service-aliases')>()
  return { ...real, listAllAliases: listAllAliasesMock }
})
vi.mock('@/api/scenario-composer', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/scenario-composer')>()
  return { ...real, precheckRun: precheckRunMock }
})
vi.mock('@/api/execConfigs', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/execConfigs')>()
  return {
    ...real, listExecConfigs: listExecConfigsMock, listProjectExecConfigs: listProjectExecConfigsMock,
  }
})
vi.mock('@/api/environments', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/environments')>()
  return { ...real, listEnvironments: vi.fn().mockResolvedValue([]) }
})

const OPTIONS: SchemeV2['options'] =
  { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null }
const DEFAULT_SCHEME: SchemeV2 = {
  schemeId: 'rs-def', name: '默认方案', isDefault: true, revision: 1, schemeUid: 'u-def',
  dataSetSelection: [], injectionEntryIds: [], serviceBindings: {}, options: OPTIONS,
}
/** 固定了「压测」这一套(行 2)的自建方案 */
const PINNED: SchemeV2 = {
  schemeId: 'rs-1', name: '冒烟', isDefault: false, revision: 3, schemeUid: 'u-1',
  dataSetSelection: [{ datasetId: 'ds-1' }], injectionEntryIds: [],
  serviceBindings: { fin: { alias: 'fin-maker' } }, options: OPTIONS,
  execConfigId: 2,
}
const PERSONAL: ExecConfigRow[] = [
  { id: 5, name: '我的 SIT', isDefault: true, revision: 0, systems: [] },
  { id: 6, name: '我的 UAT', isDefault: false, revision: 0, systems: [] },
]
const PROJECT: ExecConfigRow[] = [
  { id: 1, name: '常设', isDefault: true, revision: 0, systems: [] },
  { id: 2, name: '压测', isDefault: false, revision: 0, systems: [] },
]
const aliasRow = (aliasName: string, baseService: string): ServiceAliasRow =>
  ({ aliasName, baseService, slot: null, kind: 'plate', envId: null,
    refMode: 'default', refUsername: null, display: '', createdAt: '', updatedAt: '' })

const pass = (over: Partial<PrecheckResult> = {}): PrecheckResult => ({
  scenarioId: 'sc-1', schemeId: 'rs-1', found: true, schemeFound: true, schemeValid: true,
  deadDatasetIds: [], danglingEntryIds: [], unboundServices: [],
  ...over,
})
type MountOpts = {
  precheck?: boolean
  execPicker?: boolean
  schemes?: SchemeV2[]
  initialSchemeId?: string | null
  /** 宿主给的初值(编排页调试条的值 = 项目工作选择 / 临时改选) */
  initialExecChoice?: string
}
function mountPanel(o: MountOpts = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }],
  })
  const push = vi.spyOn(router, 'push').mockResolvedValue(undefined)
  const w = mount(RunConfigPanel, {
    props: {
      footer: true, projectId: 7,
      scenario: { meta: { scenarioId: 'sc-1', name: '场景' }, stepCount: 2 } as never,
      schemes: o.schemes ?? [DEFAULT_SCHEME, PINNED],
      serviceRows: [{ service: 'fin', declaredUrl: null }],
      dataSets: [{ datasetId: 'ds-1', scenarioId: 'sc-1', name: 'DS-1', rowCount: 2, preview: [] }],
      initialSchemeId: o.initialSchemeId ?? null,
      initialExecChoice: o.initialExecChoice,
      precheck: o.precheck ?? true,
      execPicker: o.execPicker ?? true,
    },
    global: { plugins: [router], stubs: { EffectivePreviewDialog: true, QTip: true } },
  })
  return { w, push }
}

/** 带宿主 provide 的挂载(改造计划 S15:entries 由宿主从 stores/project 读了 provide 进来;
 *  面板 inject)。返回面板那一层:emitted / 子组件查询都与直接挂载同形 */
function mountProvided(entries: ProjectEntries | null, o: MountOpts = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }],
  })
  vi.spyOn(router, 'push').mockResolvedValue(undefined)
  const Host = defineComponent({
    setup() {
      provideExecEntries(computed(() => entries))
      return () => h(RunConfigPanel, {
        footer: true, projectId: 7,
        scenario: { meta: { scenarioId: 'sc-1', name: '场景' }, stepCount: 2 } as never,
        schemes: o.schemes ?? [DEFAULT_SCHEME, PINNED],
        serviceRows: [{ service: 'fin', declaredUrl: null }],
        dataSets: [{ datasetId: 'ds-1', scenarioId: 'sc-1', name: 'DS-1', rowCount: 2, preview: [] }],
        initialSchemeId: o.initialSchemeId ?? null,
        precheck: true, execPicker: true,
      })
    },
  })
  const host = mount(Host, {
    global: { plugins: [router], stubs: { EffectivePreviewDialog: true, QTip: true } },
  })
  return host.findComponent(RunConfigPanel)
}

const stateText = (w: ReturnType<typeof mount>) => w.get('[data-testid="run-precheck-state"]').text()
const confirmBtn = (w: ReturnType<typeof mount>) => w.get('[data-testid="run-confirm"]')
const lastItem = (): PrecheckItem => precheckRunMock.mock.calls.at(-1)![0][0]
const preview = (w: ReturnType<typeof mount>) => w.findComponent({ name: 'EffectivePreviewDialog' })

beforeEach(() => {
  precheckRunMock.mockReset()
  precheckRunMock.mockResolvedValue([pass()])
  listAllAliasesMock.mockReset()
  listAllAliasesMock.mockResolvedValue([aliasRow('fin', 'fin'), aliasRow('fin-maker', 'fin')])
  listExecConfigsMock.mockReset()
  listExecConfigsMock.mockResolvedValue(PERSONAL)
  listProjectExecConfigsMock.mockReset()
  listProjectExecConfigsMock.mockResolvedValue(PROJECT)
})

describe('RunConfigPanel · 新版交互契约(改造计划 S08)', () => {
  const confirmOpts = (w: ReturnType<typeof mount>) => w.emitted('confirm')!.at(-1)![1] as Record<string, unknown>

  it('开关缺省关:预检入参、确认载荷、生效预览入参都不带标记与证据(与此前逐字节同形)', async () => {
    expect(execContract.enabled).toBe(false)
    precheckRunMock.mockResolvedValue([pass({ scenarioRevision: 4, inputCredential: 'tok' } as Partial<PrecheckResult>)])
    const { w } = mountPanel({ initialSchemeId: 'rs-1' })
    await flushPromises()
    expect(lastItem()).not.toHaveProperty('execConfigContract')
    expect(preview(w).props('execConfigContract')).toBeUndefined()
    await confirmBtn(w).trigger('click')
    const opts = confirmOpts(w)
    expect(opts).not.toHaveProperty('execConfigContract')
    expect(opts).not.toHaveProperty('expectedScenarioRevision')
    expect(opts).not.toHaveProperty('inputCredential')
  })

  it('开关开:预检入参与生效预览带标记;通过后确认载荷带标记 + 回包的证据两样', async () => {
    execContract.enabled = true
    try {
      precheckRunMock.mockResolvedValue([pass({
        resourceVersion: 'rv-1', scenarioRevision: 4, inputCredential: 'cred-1',
      } as Partial<PrecheckResult>)])
      const { w } = mountPanel({ initialSchemeId: 'rs-1' })
      await flushPromises()
      expect(lastItem()).toEqual(expect.objectContaining({ execConfigContract: 'v2' }))
      expect(preview(w).props('execConfigContract')).toBe('v2')
      expect(stateText(w)).toContain('检查通过')
      await confirmBtn(w).trigger('click')
      expect(confirmOpts(w)).toMatchObject({
        execConfigContract: 'v2', expectedResourceVersion: 'rv-1',
        expectedScenarioRevision: 4, inputCredential: 'cred-1',
      })
    } finally {
      execContract.enabled = false
    }
  })

  it('开关开而回包没有凭据 / 场景版本:确认带标记、不带证据(由后端 422 点名,不悄悄按旧规则发)', async () => {
    execContract.enabled = true
    try {
      precheckRunMock.mockResolvedValue([pass()])
      const { w } = mountPanel({ initialSchemeId: 'rs-1' })
      await flushPromises()
      await confirmBtn(w).trigger('click')
      const opts = confirmOpts(w)
      expect(opts).toHaveProperty('execConfigContract', 'v2')
      expect(opts).not.toHaveProperty('expectedScenarioRevision')
      expect(opts).not.toHaveProperty('inputCredential')
    } finally {
      execContract.enabled = false
    }
  })

  it('按项目(改造计划 S15):宿主 provide 的 entries 说本项目 v2 开着 —— 兜底开关关着也带标记与证据', async () => {
    expect(execContract.enabled).toBe(false)
    precheckRunMock.mockResolvedValue([pass({
      resourceVersion: 'rv-2', scenarioRevision: 5, inputCredential: 'cred-2',
    } as Partial<PrecheckResult>)])
    const w = mountProvided({ contractV2: true, schemeBatch: true, schemeEdit: true }, { initialSchemeId: 'rs-1' })
    await flushPromises()
    expect(lastItem()).toEqual(expect.objectContaining({ execConfigContract: 'v2' }))
    expect(preview(w).props('execConfigContract')).toBe('v2')
    await confirmBtn(w).trigger('click')
    expect(confirmOpts(w)).toMatchObject({
      execConfigContract: 'v2', expectedResourceVersion: 'rv-2',
      expectedScenarioRevision: 5, inputCredential: 'cred-2',
    })
  })

  it('按项目(改造计划 S15):本项目 v2 关着 —— 兜底开关开着也不带(按项目,不是按部署);没 provide 才落兜底', async () => {
    execContract.enabled = true
    try {
      precheckRunMock.mockResolvedValue([pass({ resourceVersion: 'rv-3', scenarioRevision: 6, inputCredential: 'cred-3' } as Partial<PrecheckResult>)])
      const w = mountProvided({ contractV2: false, schemeBatch: false, schemeEdit: true }, { initialSchemeId: 'rs-1' })
      await flushPromises()
      expect(lastItem()).not.toHaveProperty('execConfigContract')
      expect(preview(w).props('execConfigContract')).toBeUndefined()
      await confirmBtn(w).trigger('click')
      expect(confirmOpts(w)).not.toHaveProperty('execConfigContract')
      expect(confirmOpts(w)).not.toHaveProperty('inputCredential')
      expect(confirmOpts(w)).toMatchObject({ expectedResourceVersion: 'rv-3' })
    } finally {
      execContract.enabled = false
    }
  })

  it('发起被后端判 409 precheck_input_changed:旧的「通过」作废,按当前入参重跑预检;结论条单说「输入有变化」,重新检查通过、再次确认后才收起', async () => {
    const { w } = mountPanel({ initialSchemeId: 'rs-1' })
    await flushPromises()
    expect(stateText(w)).toContain('检查通过')
    expect(precheckRunMock).toHaveBeenCalledTimes(1)
    expect(w.find('[data-testid="run-input-changed"]').exists()).toBe(false)
    precheckRunMock.mockResolvedValue([pass({ schemeValid: false })])
    await w.setProps({ lastRunErrorCode: 'precheck_input_changed' })
    await flushPromises()
    expect(precheckRunMock).toHaveBeenCalledTimes(2)
    expect(stateText(w)).toContain('检查未过')
    expect(confirmBtn(w).attributes('disabled')).toBeDefined()
    // 说明行单说这一种(不与版本冲突 / 资源变化混在一起):预检之后输入有变化、重新检查后再确认
    const line = w.get('[data-testid="run-input-changed"]')
    expect(line.text()).toContain('输入有变化')
    // 改一下条件(执行配置)→ 按新入参重检,通过;说明行在再次确认之前还挂着
    precheckRunMock.mockResolvedValue([pass()])
    await w.get('[data-testid="run-exec-config"]').setValue('6')
    await flushPromises()
    expect(stateText(w)).toContain('检查通过')
    expect(w.find('[data-testid="run-input-changed"]').exists()).toBe(true)
    const before = w.emitted('confirm')?.length ?? 0
    await confirmBtn(w).trigger('click')
    await flushPromises()
    expect(w.emitted('confirm')?.length ?? 0).toBe(before + 1)
    expect(w.find('[data-testid="run-input-changed"]').exists()).toBe(false)
  })

  it('旧兼容方案(带固定配置 / 组合 / 绑定)不套工作选择的初值:按跟随用它自己的;在弹窗里改选仍是明确的动作;新方案照初值', async () => {
    const compat: SchemeV2 = { ...PINNED, schemeId: 'rs-c', schemeUid: 'u-c', compatKind: 'compat', compatReasons: ['pin'] }
    const { w } = mountPanel({ schemes: [DEFAULT_SCHEME, PINNED, compat], initialSchemeId: 'rs-c', initialExecChoice: '6' })
    await flushPromises()
    expect(lastItem()).not.toHaveProperty('execConfigId')          // 跟随:方案固定了就用它自己固定的那一套
    expect((w.get('[data-testid="run-exec-config"]').element as HTMLSelectElement).value).toBe('')
    await w.get('[data-testid="run-exec-config"]').setValue('6')
    await flushPromises()
    expect(lastItem()).toMatchObject({ execConfigId: 6 })          // 用户改选照旧
    // 新方案(无绑定):初值照套
    const fresh = mountPanel({ schemes: [DEFAULT_SCHEME, PINNED], initialSchemeId: 'rs-1', initialExecChoice: '6' })
    await flushPromises()
    expect(lastItem()).toMatchObject({ execConfigId: 6 })
    fresh.w.unmount()
  })
})
