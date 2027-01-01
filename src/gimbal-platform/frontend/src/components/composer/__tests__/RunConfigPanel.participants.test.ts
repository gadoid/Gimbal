/**
 * RunConfigPanel 的「参与者」一节与请求级的临时调整(第三步第三片,Q05
 * 「仅本次使用」;台账 §3.152)。直接挂面板(同 precheck 用例的做法),核对:
 * - 宿主传了声明才出这一节;不传(执行器右栏)时预览不为参与者取数、载荷不带键;
 * - 明细取自生效预览,入参与发起同一份上下文(方案 / 绑定 / 凭证来源 /
 *   执行配置 / 版本对);行上是 参与者 / 服务 / 用于 / 身份条目 / 账户 / 来源;
 * - 就地补齐:缺口的「补齐」打开抽屉(候选按当前凭证来源取)→「仅本次使用」
 *   之后,预览、预检、确认载荷带同一份 participantOverrides,行上写
 *   「本次临时 · 原为缺口」;已匹配的行写「原 <执行配置里的条目>」;
 * - 恢复(单条 / 全部)后三处都不再带;发起被拒时的恢复键;
 * - 预检未过的缺口行有页内的「就地补齐」;调整不合法那一行有「恢复全部」;
 * - 预览读失败:报错 + 重试,不显示成「没有参与者」;
 * - 生效预览弹层收到同一份调整。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import RunConfigPanel from '@/components/composer/RunConfigPanel.vue'
import type { PrecheckItem, PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import type { ExecConfigRow } from '@/api/execConfigs'
import type { ServiceAliasRow } from '@/api/service-aliases'
import type { ParticipantCandidates, PreviewRequest } from '@/api/runs'
import ParticipantAdjustDrawer from '@/components/runs/ParticipantAdjustDrawer.vue'
import type { ScenarioParticipant } from '@/types/plate'

const mocks = vi.hoisted(() => ({
  listAllAliases: vi.fn(), precheckRun: vi.fn(), listExecConfigs: vi.fn(),
  listProjectExecConfigs: vi.fn(), preview: vi.fn(), candidates: vi.fn(),
  getExecConfig: vi.fn(), getProjectExecConfig: vi.fn(), createExecConfig: vi.fn(),
  createProjectExecConfig: vi.fn(), getProjectContext: vi.fn(), confirm: vi.fn(),
}))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: mocks.confirm, promptAction: vi.fn(),
}))
vi.mock('@/api/service-aliases', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/service-aliases')>()
  return { ...real, listAllAliases: mocks.listAllAliases }
})
vi.mock('@/api/scenario-composer', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/scenario-composer')>()
  return { ...real, precheckRun: mocks.precheckRun }
})
vi.mock('@/api/execConfigs', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/execConfigs')>()
  return {
    ...real, listExecConfigs: mocks.listExecConfigs,
    listProjectExecConfigs: mocks.listProjectExecConfigs,
    getExecConfig: mocks.getExecConfig, getProjectExecConfig: mocks.getProjectExecConfig,
    createExecConfig: mocks.createExecConfig, createProjectExecConfig: mocks.createProjectExecConfig,
  }
})
vi.mock('@/api/projects', () => ({ getProjectContext: mocks.getProjectContext }))
vi.mock('@/api/environments', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/environments')>()
  return { ...real, listEnvironments: vi.fn().mockResolvedValue([{ id: 1, name: 'SIT' }]) }
})
vi.mock('@/api/runs', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/runs')>()
  return {
    ...real, previewEffectiveConfig: mocks.preview, getParticipantCandidates: mocks.candidates,
  }
})
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ can: () => true }) }))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

const OPTIONS: SchemeV2['options'] =
  { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null }
const DEFAULT_SCHEME: SchemeV2 = {
  schemeId: 'rs-def', name: '默认方案', isDefault: true, revision: 1, schemeUid: 'u-def',
  dataSetSelection: [], injectionEntryIds: [], options: OPTIONS,
}
const CONFIGS: ExecConfigRow[] = [{ id: 5, name: '我的 SIT', isDefault: true, revision: 0, systems: [] }]
const SVC = 'pay-service'
const MAKER = 'p-maker-pay-service'
const CHECKER = 'p-checker-pay-service'
const DECL: ScenarioParticipant[] = [
  { key: 'maker', display: '制单人', services: { [SVC]: MAKER } },
  { key: 'checker', display: '复核人', services: { [SVC]: CHECKER } },
]

const pass = (over: Partial<PrecheckResult> = {}): PrecheckResult => ({
  scenarioId: 'sc-1', schemeId: 'rs-def', found: true, schemeFound: true, schemeValid: true,
  deadDatasetIds: [], danglingEntryIds: [], unboundServices: [],
  ...over,
})

/** 生效预览:制单人在执行配置里没有映射(缺口),复核人映射到 qa-checker;
 *  请求带了临时调整,被调整的那一格就按它解析(与后端同一条规则) */
function previewOf(body: PreviewRequest, opts: { checkerNoAccount?: boolean } = {}) {
  const over = (label: string) => body.participantOverrides?.find((o) => o.key === keyOf(label))
  const rows = [
    { key: 'maker', display: '制单人', service: SVC, label: MAKER, steps: [1, 3], hooks: [] as string[] },
    { key: 'checker', display: '复核人', service: SVC, label: CHECKER, steps: [], hooks: ['setup'] },
  ].map((base) => {
    const o = over(base.label)
    const mapped = base.key === 'checker' ? 'qa-checker' : null
    return {
      ...base,
      identity: o ? o.identity : mapped,
      source: o ? 'request_override' as const : mapped ? 'exec_config' as const : null,
      ...(o ? { originalIdentity: mapped } : {}),
      // 匹配到了条目、但所选池里没有它引用的账户(account 为 null)
      account: (!o && base.key === 'checker' && opts.checkerNoAccount)
        ? null
        : { id: o ? 99 : 12, username: o ? 'temp01' : 'checker01', envId: 1, isDefault: false },
    }
  })
  return {
    env: null, services: {}, missingAuths: [], carry: {}, carryDefaults: {},
    auths: {}, participants: rows,
    // 另存小件:生效预览带解析出来的那一套(与后端回包同形)
    execConfigId: 5, execConfigSource: 'user',
  }
}
function keyOf(label: string): string {
  return label === MAKER ? 'maker' : 'checker'
}

const CANDIDATES: ParticipantCandidates = {
  key: 'maker', display: '制单人', service: SVC, label: MAKER, baseService: SVC,
  system: 'pay', credentialSource: 'personal',
  candidates: [
    { aliasName: 'qa-temp', display: null, envId: 1, baseService: SVC, refMode: 'username',
      account: { id: 99, username: 'temp01', envId: 1, isDefault: false }, problem: null, loginUrl: 'http://l' },
  ],
  poolAccounts: [{ id: 99, username: 'temp01', envId: 1, isDefault: false }],
}

const CUSTOM: SchemeV2 = {
  schemeId: 'rs-1', name: '冒烟', isDefault: false, revision: 3, schemeUid: 'u-1',
  dataSetSelection: [{ datasetId: 'ds-1' }], injectionEntryIds: [],
  options: OPTIONS,
}
type MountOpts = {
  decls?: ScenarioParticipant[]; footer?: boolean; projectId?: number | null
  schemes?: SchemeV2[]; initialSchemeId?: string | null
  initialExecChoice?: string | null
  initialParticipantOverrides?: Array<{ key: string; service: string; identity: string }> | null
}
function mountPanel(o: MountOpts = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }],
  })
  const w = mount(RunConfigPanel, {
    props: {
      footer: o.footer ?? true, projectId: o.projectId === undefined ? 7 : o.projectId,
      scenario: { meta: { scenarioId: 'sc-1', name: '下单' }, stepCount: 3 } as never,
      schemes: o.schemes ?? [DEFAULT_SCHEME],
      initialSchemeId: o.initialSchemeId ?? null,
      // 自建方案引用的数据集要在(否则方案判失效、确认不发)
      dataSets: [{ datasetId: 'ds-1', scenarioId: 'sc-1', name: 'DS-1', rowCount: 2, preview: [] }],
      serviceRows: [{ service: SVC, declaredUrl: null }],
      participantDecls: o.decls ?? DECL,
      precheck: true, execPicker: true,
      ...(o.initialExecChoice != null ? { initialExecChoice: o.initialExecChoice } : {}),
      ...(o.initialParticipantOverrides != null
        ? { initialParticipantOverrides: o.initialParticipantOverrides } : {}),
    },
    attachTo: document.body,
    global: { plugins: [router], stubs: { EffectivePreviewDialog: true, QTip: true } },
  })
  return { w }
}
const lastPreview = (): PreviewRequest => mocks.preview.mock.calls.at(-1)![0]
const lastItem = (): PrecheckItem => mocks.precheckRun.mock.calls.at(-1)![0][0]
const confirmOpts = (w: ReturnType<typeof mount>): Record<string, unknown> =>
  w.emitted('confirm')!.at(-1)![1] as Record<string, unknown>
const row = (label: string) =>
  document.body.querySelector(`[data-testid="run-participant-${label}"]`)!.textContent!.replace(/\s+/g, ' ')
async function click(sel: string): Promise<void> {
  const el = document.body.querySelector(sel)
  if (!el) throw new Error(`no ${sel}`)
  el.dispatchEvent(new MouseEvent('click', { bubbles: true }))
  await flushPromises()
}

beforeEach(() => {
  document.body.innerHTML = ''
  for (const m of Object.values(mocks)) m.mockReset()
  mocks.listAllAliases.mockResolvedValue([{ aliasName: 'qa-checker', baseService: SVC } as ServiceAliasRow])
  mocks.listExecConfigs.mockResolvedValue(CONFIGS)
  mocks.listProjectExecConfigs.mockResolvedValue([])
  mocks.preview.mockImplementation(async (body: PreviewRequest) => previewOf(body))
  mocks.candidates.mockResolvedValue(CANDIDATES)
  // 另存弹窗打开时现取项目 context(判项目档可不可选):缺省读不到 = 按不共享处理
  mocks.getProjectContext.mockResolvedValue({ kind: 'private', effectivePermissions: {} })
  mocks.confirm.mockResolvedValue(true)
  // 制单人没有映射 = 缺口(后端:带缺口时 schemeValid=false);带了它的临时调整就没有缺口
  mocks.precheckRun.mockImplementation(async ([item]: PrecheckItem[]) => {
    const gaps = item.participantOverrides?.some((o) => o.key === 'maker')
      ? [] : [{ key: 'maker', display: '制单人', service: SVC, label: MAKER }]
    return [pass({ participantGaps: gaps, schemeValid: gaps.length === 0 })]
  })
})

describe('RunConfigPanel · 参与者一节', () => {
  it('宿主没传声明(执行器右栏):没有这一节,预览不为参与者取数,确认载荷不带键', async () => {
    mocks.precheckRun.mockResolvedValue([pass()])
    const { w } = mountPanel({ decls: [] })
    await flushPromises()
    expect(document.body.querySelector('[data-testid="run-participants"]')).toBeNull()
    expect(mocks.preview).not.toHaveBeenCalled()
    await w.get('[data-testid="run-confirm"]').trigger('click')
    expect(confirmOpts(w)).not.toHaveProperty('participantOverrides')
  })

  it('传了声明:按当前上下文取生效预览,行上是 参与者 / 服务 / 用于 / 条目 / 账户 / 来源', async () => {
    mountPanel()
    await flushPromises()
    expect(mocks.preview).toHaveBeenCalledTimes(1)
    expect(lastPreview()).toMatchObject({
      scenarioId: 'sc-1', schemeId: 'rs-def',
      credentialSource: 'personal', expectedRevision: 1, expectedSchemeUid: 'u-def',
    })
    expect(lastPreview()).not.toHaveProperty('participantOverrides')
    expect(row(MAKER)).toContain('制单人 · maker')
    expect(row(MAKER)).toContain('第 1、3 步')
    expect(row(MAKER)).toContain('未匹配')
    expect(row(MAKER)).toContain('—')
    expect(row(CHECKER)).toContain('前置')
    expect(row(CHECKER)).toContain('qa-checker')
    expect(row(CHECKER)).toContain('checker01')
    expect(row(CHECKER)).toContain('执行配置')
    expect(document.body.querySelector(`[data-testid="run-participant-fill-${MAKER}"]`)).not.toBeNull()
    expect(document.body.querySelector(`[data-testid="run-participant-adjust-${CHECKER}"]`)!.textContent).toContain('临时调整')
    expect(document.body.querySelector('[data-testid="run-participant-adjust-count"]')).toBeNull()
  })

  it('就地补齐:缺口的「补齐」打开抽屉(候选按当前凭证来源取)→「仅本次使用」后三处带同一份调整', async () => {
    const { w } = mountPanel()
    await flushPromises()
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    // 改造计划 S09 起请求另带所选方案的方案号(后端据此认「方案固定了配置」的圈定)
    expect(mocks.candidates).toHaveBeenCalledWith({
      scenarioId: 'sc-1', key: 'maker', service: SVC, credentialSource: 'personal',
      schemeId: 'rs-def',
    })
    expect(document.body.querySelector('[data-testid="pad-sheet"]')).not.toBeNull()

    await click('[data-testid="pad-pick-qa-temp"]')
    await click('[data-testid="pad-apply"]')
    await flushPromises()
    expect(document.body.querySelector('[data-testid="pad-sheet"]')).toBeNull()
    const over = [{ key: 'maker', service: SVC, identity: 'qa-temp' }]
    expect(lastPreview().participantOverrides).toEqual(over)
    expect(lastItem().participantOverrides).toEqual(over)
    expect(row(MAKER)).toContain('qa-temp')
    expect(row(MAKER)).toContain('temp01')
    expect(row(MAKER)).toContain('本次临时 · 原为缺口')
    expect(row(MAKER)).not.toContain('未匹配')
    expect(document.body.querySelector('[data-testid="run-participant-adjust-count"]')!.textContent).toContain('临时调整 1 项')
    expect(document.body.querySelector(`[data-testid="run-participant-restore-${MAKER}"]`)).not.toBeNull()

    await w.get('[data-testid="run-confirm"]').trigger('click')
    expect(confirmOpts(w).participantOverrides).toEqual(over)
  })

  it('另存为执行配置(2026-12-25 小件):抽屉里选了条目点「另存为执行配置」→ 配套弹窗带解析出来的那一套与这一格;这次执行不被改变', async () => {
    mountPanel()
    await flushPromises()
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    // 底 = 生效预览解析出来的那一套(「我的 SIT」),抽屉出另存键
    expect(document.body.querySelector('[data-testid="pad-save-as"]')!.textContent).toContain('另存为执行配置')
    await click('[data-testid="pad-pick-qa-temp"]')
    await click('[data-testid="pad-save-as"]')
    await flushPromises()
    // 配套弹窗:基础配置与这一格都列出来,名称预填;确认拼装后建为个人配置
    expect(document.body.textContent).toMatch(/另存为(个人)?执行配置/)   // 标题随项目种类在两种之间切(自评审整改)
    expect(document.body.querySelector('[data-testid="ecsa-item-base"]')!.textContent).toContain('我的 SIT')
    expect(document.body.querySelector('[data-testid="ecsa-item-overrides"]')!.textContent).toContain(`maker × ${SVC} → qa-temp`)
    expect((document.body.querySelector('[data-testid="ecsa-name"]') as HTMLInputElement).value).toBe('我的 SIT · 另存')
    // 另存不是应用:这次的临时调整仍为空、预览载荷不变
    expect(document.body.querySelector('[data-testid="run-participant-adjust-count"]')).toBeNull()
    expect(lastPreview().participantOverrides).toBeUndefined()
  })

  it('已匹配的行也能临时调整:写「原 <执行配置里的条目>」;同一格再换一个只留一条', async () => {
    mountPanel()
    await flushPromises()
    await click(`[data-testid="run-participant-adjust-${CHECKER}"]`)
    mocks.candidates.mockResolvedValue({ ...CANDIDATES, key: 'checker', label: CHECKER })
    await flushPromises()
    expect(mocks.candidates.mock.calls.at(-1)![0].key).toBe('checker')
    expect(document.body.querySelector('[data-testid="pad-current"]')!.textContent).toContain('执行配置里匹配到:qa-checker')
    await click('[data-testid="pad-pick-qa-temp"]')
    await click('[data-testid="pad-apply"]')
    expect(row(CHECKER)).toContain('本次临时 · 原 qa-checker')
    // 第二次打开是「换一个」+「恢复」
    expect(document.body.querySelector(`[data-testid="run-participant-adjust-${CHECKER}"]`)!.textContent).toContain('换一个')
    mocks.candidates.mockResolvedValue({
      ...CANDIDATES,
      candidates: [...CANDIDATES.candidates,
        { aliasName: 'qa-temp2', display: null, envId: 1, baseService: SVC, refMode: 'username',
          account: { id: 98, username: 'temp02', envId: 1, isDefault: false }, problem: null, loginUrl: 'http://l' }],
    })
    await click(`[data-testid="run-participant-adjust-${CHECKER}"]`)
    await click('[data-testid="pad-pick-qa-temp2"]')
    await click('[data-testid="pad-apply"]')
    expect(lastItem().participantOverrides).toEqual([{ key: 'checker', service: SVC, identity: 'qa-temp2' }])
  })

  it('恢复(单条 / 全部)后三处都不再带', async () => {
    const { w } = mountPanel()
    await flushPromises()
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    await click('[data-testid="pad-pick-qa-temp"]')
    await click('[data-testid="pad-apply"]')
    await click(`[data-testid="run-participant-restore-${MAKER}"]`)
    expect(lastPreview()).not.toHaveProperty('participantOverrides')
    expect(lastItem()).not.toHaveProperty('participantOverrides')
    expect(row(MAKER)).toContain('未匹配')
    expect(document.body.querySelector('[data-testid="run-participant-adjust-count"]')).toBeNull()

    // 抽屉里的「恢复」(已临时过的那一格再打开)
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    await click('[data-testid="pad-pick-qa-temp"]')
    await click('[data-testid="pad-apply"]')
    await click(`[data-testid="run-participant-adjust-${MAKER}"]`)
    await click('[data-testid="pad-restore"]')
    expect(lastItem()).not.toHaveProperty('participantOverrides')

    // 全部恢复(恢复后制单人又是缺口、预检未过,运行键不可用 —— 与没调整过一样)
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    await click('[data-testid="pad-pick-qa-temp"]')
    await click('[data-testid="pad-apply"]')
    expect(w.get('[data-testid="run-confirm"]').attributes('disabled')).toBeUndefined()
    await click('[data-testid="run-participant-restore-all"]')
    expect(lastItem()).not.toHaveProperty('participantOverrides')
    expect(w.get('[data-testid="run-confirm"]').attributes('disabled')).toBeDefined()
  })

  it('换了凭证来源:参与者按新的来源重取,抽屉里的候选也是', async () => {
    mountPanel()
    await flushPromises()
    const before = mocks.preview.mock.calls.length
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    ;(document.body.querySelector('[data-testid="pad-pick-qa-temp"]') as HTMLElement).click()
    await click('[data-testid="pad-apply"]')
    await setCredential('project')
    expect(mocks.preview.mock.calls.length).toBeGreaterThan(before)
    expect(lastPreview().credentialSource).toBe('project')
    expect(lastPreview().participantOverrides).toEqual([{ key: 'maker', service: SVC, identity: 'qa-temp' }])
    await click(`[data-testid="run-participant-adjust-${MAKER}"]`)
    expect(mocks.candidates.mock.calls.at(-1)![0].credentialSource).toBe('project')
  })

  it('生效预览弹层收到同一份调整', async () => {
    const { w } = mountPanel()
    await flushPromises()
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    await click('[data-testid="pad-pick-qa-temp"]')
    await click('[data-testid="pad-apply"]')
    const dialog = w.findComponent({ name: 'EffectivePreviewDialog' })
    expect(dialog.props('participantOverrides')).toEqual([{ key: 'maker', service: SVC, identity: 'qa-temp' }])
  })

  it('选的是自建方案:调整同样进预览、预检与确认载荷(两条方案路径都带;批 2 后预览透传右栏改绑,方案不再自带绑定)', async () => {
    const { w } = mountPanel({ schemes: [DEFAULT_SCHEME, CUSTOM], initialSchemeId: 'rs-1' })
    await flushPromises()
    expect(lastPreview().schemeId).toBe('rs-1')
    // 批 2(0086):方案不再自带 serviceBindings —— 预览透传右栏显式改绑的
    // 那一份;没改过 = 空对象(此前透传方案自带的 qa-other)
    expect(lastPreview().serviceBindings).toEqual({})
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    await click('[data-testid="pad-pick-qa-temp"]')
    await click('[data-testid="pad-apply"]')
    const over = [{ key: 'maker', service: SVC, identity: 'qa-temp' }]
    expect(lastPreview().schemeId).toBe('rs-1')
    expect(lastPreview().participantOverrides).toEqual(over)
    expect(lastItem().participantOverrides).toEqual(over)
    expect(row(MAKER)).toContain('本次临时 · 原为缺口')
    await w.get('[data-testid="run-confirm"]').trigger('click')
    expect(confirmOpts(w).participantOverrides).toEqual(over)
  })

  it('评审 P1-03:预览绑定与发起同一份拼装 —— 默认方案上临时换绑后切到自建方案,预览不再残留换绑(与确认载荷同口径)', async () => {
    // 默认方案态临时换绑 → 切到自建方案:预览的 serviceBindings 必须与
    // currentPayload(自建方案不带绑定)一致,不残留默认方案上的临时换绑
    const { w } = mountPanel({ schemes: [DEFAULT_SCHEME, CUSTOM] })
    await flushPromises()
    // 默认方案态:换绑 qa-checker 进右栏
    await w.get('[data-testid="binding-alias"]').setValue('qa-checker')
    await flushPromises()
    expect(lastPreview().schemeId).toBe('rs-def')
    expect(lastPreview().serviceBindings).toEqual({ [SVC]: { alias: 'qa-checker' } })
    // 切到自建方案:预览与发起同口径 —— 自建方案不带绑定、右栏改绑
    // 只属于默认方案态(修前 previewBindings 独立拼装,qa-checker 残留)
    await w.get('[data-testid="scheme-chip-rs-1"]').trigger('click')
    await flushPromises()
    expect(lastPreview().schemeId).toBe('rs-1')
    expect(lastPreview().serviceBindings).toEqual({})
  })

  it('匹配到了条目、但所选池里没有它引用的账户:账户一栏写「取不到账户」,不是「—」', async () => {
    mocks.preview.mockImplementation(async (body: PreviewRequest) => previewOf(body, { checkerNoAccount: true }))
    mountPanel()
    await flushPromises()
    expect(row(CHECKER)).toContain('qa-checker')
    expect(row(CHECKER)).toContain('取不到账户')
    expect(row(MAKER)).toContain('未匹配')
    expect(row(MAKER)).not.toContain('取不到账户')
  })

  it('右栏内嵌(footer=false)带了声明:change 载荷同样带调整', async () => {
    const { w } = mountPanel({ footer: false })
    await flushPromises()
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    await click('[data-testid="pad-pick-qa-temp"]')
    await click('[data-testid="pad-apply"]')
    const opts = w.emitted('change')!.at(-1)![1] as Record<string, unknown>
    expect(opts.participantOverrides).toEqual([{ key: 'maker', service: SVC, identity: 'qa-temp' }])
  })
})

/** 一次可控的在途预览:resolve / reject 由用例掌握 */
function deferred<T>() {
  let resolve!: (v: T) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
  return { promise, resolve, reject }
}

describe('RunConfigPanel · 参与者取数的去重与次序', () => {
  it('改次数 / 并发不重取(与执行身份无关);换方案才重取', async () => {
    const { w } = mountPanel({ decls: DECL })
    await flushPromises()
    expect(mocks.preview).toHaveBeenCalledTimes(1)
    await w.get('[data-testid="n-runs"]').setValue('3')
    await w.get('[data-testid="parallel"]').setValue('2')
    await flushPromises()
    expect(mocks.preview).toHaveBeenCalledTimes(1)
  })

  it('晚到的旧结果不盖掉新的:换了凭证来源,先发的那次后到也不写', async () => {
    const d1 = deferred<ReturnType<typeof previewOf>>()
    mocks.preview.mockReturnValueOnce(d1.promise)
    mountPanel()
    await flushPromises()
    expect(document.body.querySelector('[data-testid="run-participants-loading"]')).not.toBeNull()

    await setCredential('project')          // 入参变了:第二次取数
    await flushPromises()
    expect(mocks.preview).toHaveBeenCalledTimes(2)
    expect(lastPreview().credentialSource).toBe('project')
    // 新的这次先到:按个人池的结论(制单人临时指过)只出现在旧的那份里
    d1.resolve({
      env: null, services: {}, missingAuths: [], carry: {}, carryDefaults: {}, auths: {},
      execConfigId: 5, execConfigSource: 'user',
      participants: [{ key: 'maker', display: '旧结论', service: SVC, label: MAKER,
        identity: 'stale', source: 'exec_config', steps: [], hooks: [], account: null }],
    })
    await flushPromises()
    expect(row(MAKER)).toContain('制单人')
    expect(row(MAKER)).not.toContain('旧结论')
    expect(document.body.querySelector('[data-testid="run-participants-loading"]')).toBeNull()
  })
})

describe('RunConfigPanel · 参与者与结论条', () => {
  it('预检未过且是参与者缺口:结论条多一个页内的「就地补齐」,点了打开第一个缺口的抽屉', async () => {
    mountPanel()
    await flushPromises()
    const gapLine = document.body.querySelector('[data-testid="runner-participant-gaps"]')!
    expect(gapLine.textContent).toContain('在「参与者」里就地补齐')
    expect(gapLine.textContent).toContain('去执行配置里为「参与者 × 服务」指定条目')
    await click('[data-testid="run-gap-fill"]')
    expect(mocks.candidates).toHaveBeenCalledTimes(1)
    expect(mocks.candidates.mock.calls.at(-1)![0].key).toBe('maker')
  })

  it('调整不合法(预检 contextError):那一行按原因说明并给「恢复全部临时调整」', async () => {
    mocks.precheckRun.mockImplementation(async ([item]: PrecheckItem[]) => [item.participantOverrides?.length
      ? pass({
        schemeValid: false,
        contextError: {
          code: 'participant_override_invalid', reason: 'target',
          message: '本次的临时调整不可用: 参与者 maker(制单人)临时指定的身份条目 qa-temp 现在属于服务 other',
        },
      })
      : pass({ participantGaps: [{ key: 'maker', display: '制单人', service: SVC, label: MAKER }], schemeValid: false })])
    mountPanel()
    await flushPromises()
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    await click('[data-testid="pad-pick-qa-temp"]')
    await click('[data-testid="pad-apply"]')
    const line = document.body.querySelector('[data-testid="run-context-error"]')!
    expect(line.textContent).toContain('临时指定的身份条目不可用')
    expect(line.textContent).toContain('qa-temp 现在属于服务 other')
    expect(line.textContent).toContain('恢复为执行配置的映射')
    // 这个码不给外链(去处在页内)
    expect(document.body.querySelector('[data-testid="run-overrides-restore"]')).not.toBeNull()
    await click('[data-testid="run-overrides-restore"]')
    expect(lastItem()).not.toHaveProperty('participantOverrides')
  })

  it('发起被拒是行级冲突(409):错误框里给「恢复全部临时调整」', async () => {
    const { w } = mountPanel()
    await flushPromises()
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    await click('[data-testid="pad-pick-qa-temp"]')
    await click('[data-testid="pad-apply"]')
    await w.setProps({
      lastRunError: '本次的临时调整与数据行的账号列指向不同的身份: @slot.p-maker-pay-service 临时用条目 qa-temp,数据集 ds-1 行 0 指向条目 qa-checker',
      lastRunErrorCode: 'participant_override_conflict',
    })
    await flushPromises()
    expect(document.body.querySelector('[data-testid="run-conflict-restore"]')).not.toBeNull()
    await click('[data-testid="run-conflict-restore"]')
    expect(lastItem()).not.toHaveProperty('participantOverrides')
    expect(document.body.querySelector('[data-testid="run-conflict-restore"]')).toBeNull()
  })

  it('预览读失败:报错 + 重试,不显示成「没有参与者」', async () => {
    mocks.preview.mockRejectedValueOnce(new Error('预读失败'))
    mountPanel()
    await flushPromises()
    expect(document.body.querySelector('[data-testid="run-participants-error"]')!.textContent).toContain('参与者解析失败:预读失败')
    expect(document.body.querySelector('[data-testid="run-participants-none"]')).toBeNull()
    expect(document.body.querySelector('[data-testid="run-participant-table"]')).toBeNull()
    await click('[data-testid="run-participants-retry"]')
    expect(document.body.querySelector('[data-testid="run-participants-error"]')).toBeNull()
    expect(row(MAKER)).toContain('制单人')
  })

  it('声明了但没有步骤引用:照实说明,不给「补齐」', async () => {
    mocks.preview.mockImplementation(async () => ({
      env: null, services: {}, missingAuths: [], carry: {}, carryDefaults: {}, auths: {},
      participants: [],
    }))
    mountPanel()
    await flushPromises()
    expect(document.body.querySelector('[data-testid="run-participants-none"]')!.textContent).toContain('没有步骤引用')
    expect(document.body.querySelector('[data-testid="run-participant-fill-undefined"]')).toBeNull()
  })
})

/** 面板挂在 body 上:直接改下拉的值(与用户操作同一个事件) */
async function setCredential(source: 'personal' | 'project'): Promise<void> {
  // 面板挂在 body 上:直接改下拉的值(与用户操作同一个事件)
  const sel = document.body.querySelector('[data-testid="credential-source"]') as HTMLSelectElement
  sel.value = source
  sel.dispatchEvent(new Event('change', { bubbles: true }))
  await flushPromises()
}

describe('RunConfigPanel · 继承画布顶部的调试条件(第三步第三片 · 画布;台账 §3.154)', () => {
  it('初值 = 宿主给的执行配置选择与调试期的调整:预览、预检、确认载荷都带;面板里恢复不回写宿主那一份', async () => {
    const inherited = [{ key: 'maker', service: SVC, identity: 'qa-temp' }]
    const { w } = mountPanel({ initialExecChoice: '5', initialParticipantOverrides: inherited })
    await flushPromises()
    expect((document.body.querySelector('[data-testid="run-exec-config"]') as HTMLSelectElement).value).toBe('5')
    expect(lastPreview()).toMatchObject({ execConfigId: 5, participantOverrides: inherited })
    expect(lastItem()).toMatchObject({ execConfigId: 5, participantOverrides: inherited })
    expect(row(MAKER)).toContain('本次临时 · 原为缺口')
    await click('[data-testid="run-confirm"]')
    expect(confirmOpts(w)).toMatchObject({
      execConfigId: 5, participantOverrides: inherited,
    })

    await click('[data-testid="run-participant-restore-all"]')
    expect(lastPreview()).not.toHaveProperty('participantOverrides')
    expect(lastItem()).not.toHaveProperty('participantOverrides')
    expect(inherited).toEqual([{ key: 'maker', service: SVC, identity: 'qa-temp' }])   // 宿主那一份没动
    w.unmount()
  })

  it('宿主没给:选择器起初是「跟随」、没有调整(与此前一致)', async () => {
    const { w } = mountPanel()
    await flushPromises()
    expect((document.body.querySelector('[data-testid="run-exec-config"]') as HTMLSelectElement).value).toBe('')
    expect(lastPreview()).not.toHaveProperty('participantOverrides')
    expect(lastPreview()).not.toHaveProperty('execConfigId')
    w.unmount()
  })
})

describe('RunConfigPanel · 逐格调整的统一与带入项(改造计划 S09;收敛稿 §2.3;台账 §3.200)', () => {
  const q = (sel: string) => document.body.querySelector(sel) as HTMLElement | null

  it('抽屉的候选请求带这次生效的配置选择与方案号(显式选的一套 / 跟随 project_default),与预览、预检同一份', async () => {
    const { w } = mountPanel({ schemes: [DEFAULT_SCHEME, CUSTOM], initialSchemeId: 'rs-1', initialExecChoice: '5' })
    await flushPromises()
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    expect(mocks.candidates).toHaveBeenCalledWith({
      scenarioId: 'sc-1', key: 'maker', service: SVC, credentialSource: 'personal',
      execConfigId: 5, schemeId: 'rs-1',
    })
    w.unmount()
    document.body.innerHTML = ''

    const follow = mountPanel({ initialExecChoice: 'project_default' })
    await flushPromises()
    await click(`[data-testid="run-participant-adjust-${CHECKER}"]`)
    expect(mocks.candidates.mock.calls.at(-1)![0]).toEqual({
      scenarioId: 'sc-1', key: 'checker', service: SVC, credentialSource: 'personal',
      execConfigMode: 'project_default', schemeId: 'rs-def',
    })
    follow.w.unmount()
  })

  it('抽屉的「现状」带这一格实际取到的账户 —— 差异块据此说账户 / 环境变没变', async () => {
    const { w } = mountPanel()
    await flushPromises()
    await click(`[data-testid="run-participant-adjust-${CHECKER}"]`)
    expect(w.findComponent(ParticipantAdjustDrawer).props('current'))
      .toMatchObject({ identity: 'qa-checker', source: 'exec_config', account: { username: 'checker01', envId: 1 } })
    w.unmount()
  })

  it('带入项明确列出:从画布调试条件带入的逐条写出、说明这里的增删不改调试那一份;没带入不出这一行', async () => {
    const { w } = mountPanel({ initialParticipantOverrides: [
      { key: 'checker', service: SVC, identity: 'qa-temp' }] })
    await flushPromises()
    const carried = q('[data-testid="run-participant-carried"]')!
    expect(carried.textContent).toContain('从画布调试条件带入 1 项')
    expect(carried.textContent).toContain(`checker × ${SVC} → qa-temp`)
    expect(carried.textContent).toContain('不改画布里的那一份')
    w.unmount()
    document.body.innerHTML = ''

    const none = mountPanel()
    await flushPromises()
    expect(q('[data-testid="run-participant-carried"]')).toBeNull()
    none.w.unmount()
  })

  it('另存的底按「预检解析值 > 生效预览解析值 > 显式 > 方案固定 > 项目默认」:预检说是项目默认行(9)、预览说是个人行(5)→ 底认预检的 9,标明是项目行 —— 弹窗直接走项目入口读,不去个人入口撞 404', async () => {
    const projectRow: ExecConfigRow = { id: 9, name: 'SIT 标准', isDefault: false, revision: 0, systems: [] }
    mocks.listProjectExecConfigs.mockResolvedValue([projectRow])
    // 生效预览解析出来的是另一行(个人配置 #5):预检回包更可靠,底认预检的
    mocks.precheckRun.mockResolvedValue([pass({ execConfigId: 9, execConfigSource: 'project_default' })])
    mocks.getProjectContext.mockResolvedValue({ kind: 'private', effectivePermissions: {} })
    mocks.getProjectExecConfig.mockResolvedValue(projectRow)
    mocks.createExecConfig.mockResolvedValue({ ...projectRow, id: 11, name: 'SIT 标准 · 另存', isDefault: false })
    const { w } = mountPanel()
    await flushPromises()
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    await click('[data-testid="pad-pick-qa-temp"]')
    await click('[data-testid="pad-save-as"]')
    await flushPromises()
    expect(q('[data-testid="ecsa-item-base"]')!.textContent).toContain('SIT 标准')
    ;(q('[data-testid="ecsa-confirm"]') as HTMLButtonElement).click()
    await flushPromises()
    expect(mocks.getProjectExecConfig).toHaveBeenCalledWith(7, 9)
    expect(mocks.getExecConfig).not.toHaveBeenCalled()       // 不去个人入口碰运气
    expect(mocks.createExecConfig).toHaveBeenCalledWith({
      name: 'SIT 标准 · 另存', systems: expect.any(Array),
    })
    // 另存不覆盖底:没有任何改底 / 设默认的调用;这次执行的临时调整仍是空
    expect(mocks.createProjectExecConfig).not.toHaveBeenCalled()
    expect(q('[data-testid="run-participant-adjust-count"]')).toBeNull()
    w.unmount()
  })
  it('预检回包没说配置、生效预览说了:底认预览解析出来的那一行(不是项目默认行,也不是显式推的)', async () => {
    mocks.listExecConfigs.mockResolvedValue([{ id: 5, name: '我的 SIT', isDefault: false, revision: 0, systems: [] }])
    mocks.listProjectExecConfigs.mockResolvedValue([
      { id: 1, name: '常设', isDefault: true, revision: 0, systems: [] }])
    mocks.precheckRun.mockResolvedValue([pass()])
    const { w } = mountPanel()
    await flushPromises()
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    await click('[data-testid="pad-pick-qa-temp"]')
    await click('[data-testid="pad-save-as"]')
    await flushPromises()
    expect(q('[data-testid="ecsa-item-base"]')!.textContent).toContain('我的 SIT')
    expect(q('[data-testid="ecsa-item-base"]')!.textContent).not.toContain('常设')
    w.unmount()
  })
})

describe('RunConfigPanel · 切换执行配置前先看哪些调整会失效(改造计划 S09 评审项;收敛稿 §2.3;台账 §3.201)', () => {
  // 收敛稿:先展示将失效的调整,确认切换后清理并复检,取消保持原值。试算 = 现有的
  // 预检入参只换配置的两个键(调整、绑定、凭证来源、版本对都不动)
  const picker = () => document.body.querySelector('[data-testid="run-exec-config"]') as HTMLSelectElement
  async function pick(v: string): Promise<void> {
    picker().value = v
    picker().dispatchEvent(new Event('change', { bubbles: true }))
    await flushPromises()
  }
  const INHERITED = [
    { key: 'maker', service: SVC, identity: 'qa-temp' },
    { key: 'checker', service: SVC, identity: 'qa-checker' },
  ]
  /** 试算(入参里还有 maker 那一格的调整)= 新配置圈外有 qa-temp;正式的预检照旧 */
  function circledOutOnProbe() {
    mocks.precheckRun.mockImplementation(async ([item]: PrecheckItem[]) => {
      if (item.participantOverrides?.some((o) => o.key === 'maker')) {
        return [pass({ notCircled: ['qa-temp'] })]
      }
      const gaps = [{ key: 'maker', display: '制单人', service: SVC, label: MAKER }]
      return [pass({ participantGaps: gaps, schemeValid: false })]
    })
  }

  it('没有调整:直接切,不问;切了按新的入参正式预检一次', async () => {
    const { w } = mountPanel()
    await flushPromises()
    mocks.precheckRun.mockClear()
    await pick('5')
    expect(picker().value).toBe('5')
    expect(mocks.precheckRun).toHaveBeenCalledTimes(1)
    expect(lastItem()).toMatchObject({ execConfigId: 5 })
    expect(mocks.confirm).not.toHaveBeenCalled()
    w.unmount()
  })

  it('有调整、新配置圈外有其中的条目:先问(写配置名与那一项);确认 → 切换、只清掉失效的那项并重新检查', async () => {
    const { w } = mountPanel({ initialParticipantOverrides: INHERITED })
    await flushPromises()
    mocks.precheckRun.mockClear()
    circledOutOnProbe()
    await pick('5')
    expect(mocks.confirm).toHaveBeenCalledTimes(1)
    const [message, title, options] = mocks.confirm.mock.calls[0]
    expect(message).toContain('我的 SIT')
    expect(message).toContain(`maker × ${SVC} → qa-temp`)
    expect(message).toContain('其余 1 项调整保留')
    expect(title).toBe('切换执行配置')
    expect(options).toMatchObject({ confirmButtonText: '切换并清掉这 1 项', cancelButtonText: '取消' })
    // 试算入参:新配置 + 现有的全部调整
    expect(mocks.precheckRun.mock.calls[0][0][0])
      .toMatchObject({ execConfigId: 5, participantOverrides: INHERITED })
    expect(picker().value).toBe('5')
    // 正式的预检 / 预览按切换后的入参重发:只剩没失效的那一项
    expect(lastItem()).toMatchObject({ execConfigId: 5, participantOverrides: [INHERITED[1]] })
    expect(lastPreview()).toMatchObject({ execConfigId: 5, participantOverrides: [INHERITED[1]] })
    expect(document.body.querySelector('[data-testid="run-participant-adjust-count"]')!.textContent)
      .toContain('1 项')
    w.unmount()
  })

  it('取消:保持原来的配置与全部调整', async () => {
    const { w } = mountPanel({ initialParticipantOverrides: INHERITED })
    await flushPromises()
    mocks.precheckRun.mockClear()
    circledOutOnProbe()
    mocks.confirm.mockResolvedValue(false)
    await pick('5')
    expect(mocks.confirm).toHaveBeenCalledTimes(1)
    expect(picker().value).toBe('')
    // 试算是最后一次预检调用:取消之后没有按新配置的正式预检 / 预览;发起的载荷照旧
    expect(mocks.precheckRun).toHaveBeenCalledTimes(1)
    expect(lastPreview()).toMatchObject({ participantOverrides: INHERITED })
    expect(lastPreview()).not.toHaveProperty('execConfigId')
    await click('[data-testid="run-confirm"]')
    expect(confirmOpts(w)).toMatchObject({ participantOverrides: INHERITED })
    expect(confirmOpts(w)).not.toHaveProperty('execConfigId')
    w.unmount()
  })

  it('试算失败:不拦切换、不问;调整先都留着,失效的那一格由切换后的正式预检点名', async () => {
    const { w } = mountPanel({ initialParticipantOverrides: INHERITED })
    await flushPromises()
    mocks.precheckRun.mockClear()
    mocks.precheckRun.mockRejectedValueOnce(new Error('网关超时'))
    await pick('5')
    expect(picker().value).toBe('5')
    expect(mocks.confirm).not.toHaveBeenCalled()
    expect(mocks.precheckRun.mock.calls[0][0][0]).toMatchObject({ execConfigId: 5, participantOverrides: INHERITED })
    expect(lastItem()).toMatchObject({ execConfigId: 5, participantOverrides: INHERITED })
    w.unmount()
  })

  it('有调整、新配置圈定都覆盖:直接切、调整全留,不问', async () => {
    const { w } = mountPanel({ initialParticipantOverrides: INHERITED })
    await flushPromises()
    mocks.precheckRun.mockClear()
    await pick('5')
    expect(mocks.confirm).not.toHaveBeenCalled()
    expect(picker().value).toBe('5')
    expect(lastItem()).toMatchObject({ execConfigId: 5, participantOverrides: INHERITED })
    w.unmount()
  })
})
