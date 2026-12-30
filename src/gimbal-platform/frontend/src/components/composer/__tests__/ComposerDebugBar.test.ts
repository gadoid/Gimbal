/**
 * ComposerDebugBar —— 编排页顶部的调试条件(第三步第三片 · 画布;页面稿 P07;
 * 台账 §3.154)。用真的 useComposerDebug(接口 mock):条件 → 结论 → 呈现的整条线。
 * 核对:
 * - 未保存只出选择器(改造计划 S07:首存前先定按哪套配置给「执行人」列候选),不出结论;
 *   已保存出摘要(配置由谁定 · 环境 · 池 · 系统数);
 * - 选执行配置 / 凭证来源 → 预览与预检按新条件重取;
 * - 有未保存的改动标「保存后更新」;读失败报错 + 重试;调整不再适用给「恢复全部」;
 * - 「检查 N」逐行列出,参与者缺口可就地补齐 —— 抽屉是共用件,默认键写「调试期间使用」;
 *   选中的条目进调试期的调整,可全部恢复;
 * - 没有运行方案时不预检,如实说。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { defineComponent, h, reactive } from 'vue'
import ComposerDebugBar from '@/components/composer/ComposerDebugBar.vue'
import { useComposerDebug } from '@/composables/useComposerDebug'
import type { EffectiveConfigPreview } from '@/api/runs'
import type { PrecheckItem, PrecheckResult } from '@/api/scenario-composer'

const confirmMock = vi.hoisted(() => vi.fn<(...args: unknown[]) => Promise<boolean>>(async () => true))
vi.mock('@/utils/confirmAction', () => ({ confirmAction: confirmMock, promptAction: vi.fn() }))

vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: vi.fn(), listProjectExecConfigs: vi.fn(),
  // 另存弹窗引的这两个:本文件只开弹窗不确认,给桩防缺出口
  getExecConfig: vi.fn(), createExecConfig: vi.fn(),
}))
vi.mock('@/api/environments', () => ({ listEnvironments: vi.fn() }))
vi.mock('@/api/accountCombos', () => ({ listAccountCombos: vi.fn().mockResolvedValue([]) }))
vi.mock('@/api/scenario-composer', () => ({ listRunSchemes: vi.fn(), precheckRun: vi.fn() }))
const candidatesMock = vi.hoisted(() => vi.fn())
vi.mock('@/api/runs', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/runs')>()
  return { ...real, previewEffectiveConfig: vi.fn(), getParticipantCandidates: candidatesMock }
})
vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return { ...actual, useRouter: () => ({ push: vi.fn() }) }
})
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ can: () => true }) }))
vi.mock('@/utils/clipboard', () => ({ copyText: vi.fn() }))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))

import { listExecConfigs, listProjectExecConfigs } from '@/api/execConfigs'
import { listEnvironments } from '@/api/environments'
import { listRunSchemes, precheckRun } from '@/api/scenario-composer'
import { previewEffectiveConfig } from '@/api/runs'

const SVC = 'b0-svc'
const LABEL = 'p-maker-b0-svc'
const wait = () => new Promise((r) => setTimeout(r, 330))
const q = (sel: string) => document.body.querySelector(sel)
const text = (sel: string) => (q(sel) as HTMLElement)?.textContent?.replace(/\s+/g, ' ') ?? ''

const PREVIEW: EffectiveConfigPreview = {
  env: { environmentId: 1, environmentSource: 'identity' },
  services: { [SVC]: { url: 'http://b0-deploy', source: 'alias' } },
  auths: {}, missingAuths: [], carry: {}, carryDefaults: {},
  execConfigId: 9, execConfigSource: 'project_default',
  participants: [{
    key: 'maker', display: '制单人', service: SVC, label: LABEL, steps: [1], hooks: [],
    identity: null, source: null, account: null,
  }],
}
const PASS = {
  scenarioId: 'sc-1', schemeId: 'rs-1', found: true, schemeFound: true, schemeValid: true,
  deadDatasetIds: [], danglingEntryIds: [], unboundServices: [], missingAuths: [],
  projectMissingAuths: [], ambiguousAuths: [], projectAmbiguousAuths: [], loginMissing: [],
  notCircled: [], participantGaps: [],
} as unknown as PrecheckResult
const GAP = {
  ...PASS, schemeValid: false,
  participantGaps: [{ key: 'maker', display: '制单人', service: SVC, label: LABEL }],
} as unknown as PrecheckResult

type Harness = { w: VueWrapper; debug: ReturnType<typeof useComposerDebug>; state: ReturnType<typeof mkState>; onPreview: ReturnType<typeof vi.fn> }
function mkState() {
  return reactive({
    sid: 'sc-1' as string | null, pid: 7 as number | null, stamp: 1, dirty: false,
    participants: [{ key: 'maker', display: '制单人', services: { [SVC]: LABEL } }],
    /** 项目工作选择(改造计划 S06):宿主从 stores/project 读;缺省跟随 */
    working: '' as string,
  })
}
async function mountBar(init: { sid?: string | null; pid?: number | null; working?: string } = {}): Promise<Harness> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }],
  })
  await router.push('/')
  await router.isReady()
  const onPreview = vi.fn()
  let debug!: ReturnType<typeof useComposerDebug>
  let state!: ReturnType<typeof mkState>
  const Parent = defineComponent({
    setup() {
      state = mkState()
      Object.assign(state, init)
      debug = useComposerDebug({
        scenarioId: () => state.sid, projectId: () => state.pid,
        participants: () => state.participants,
        savedStamp: () => state.stamp, dirty: () => state.dirty,
        workingChoice: () => state.working,
      })
      return () => h(ComposerDebugBar, {
        debug, scenarioId: state.sid, scenarioName: '下单', projectId: state.pid,
        dirty: debug.stale.value, onOpenPreview: onPreview,
      })
    },
  })
  const w = mount(Parent, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  return { w, debug, state, onPreview }
}

beforeEach(() => {
  document.body.innerHTML = ''
  candidatesMock.mockReset()
  candidatesMock.mockResolvedValue({
    key: 'maker', display: '制单人', service: SVC, label: LABEL, baseService: SVC, system: SVC,
    credentialSource: 'personal',
    candidates: [
      { aliasName: 'qa-temp', display: null, envId: 1, baseService: SVC, refMode: 'username',
        account: { id: 13, username: 'temp01', envId: 1, isDefault: false }, problem: null, loginUrl: 'http://l' },
    ],
    poolAccounts: [{ id: 13, username: 'temp01', envId: 1, isDefault: false }],
  })
  vi.mocked(listExecConfigs).mockReset().mockResolvedValue([
    { id: 3, name: '我的回归', isDefault: false, revision: 1, systems: [] }] as never)
  vi.mocked(listProjectExecConfigs).mockReset().mockResolvedValue([
    { id: 9, name: 'SIT 标准', isDefault: true, revision: 1, systems: [] }] as never)
  vi.mocked(listEnvironments).mockReset().mockResolvedValue([
    { id: 1, name: 'SIT', description: '', lines: {}, owner_id: null, is_default: false }])
  vi.mocked(listRunSchemes).mockReset().mockResolvedValue([{
    schemeId: 'rs-1', name: '默认', isDefault: true, dataSetSelection: [], injectionEntryIds: [],
    serviceBindings: {}, options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
  }])
  vi.mocked(previewEffectiveConfig).mockReset().mockResolvedValue(PREVIEW)
  vi.mocked(precheckRun).mockReset().mockResolvedValue([PASS])
})

describe('ComposerDebugBar · 前提与摘要', () => {
  it('未保存(改造计划 S07):出选择器(首存前先定按哪套配置给「执行人」列候选),不出凭证来源 / 检查 / 生效明细,不发预览与预检', async () => {
    const { w } = await mountBar({ sid: null })
    await wait()
    expect(w.find('[data-testid="debug-bar-unsaved"]').text()).toContain('保存场景后')
    expect(w.find('[data-testid="debug-bar-unsaved"]').text()).toContain('执行人')
    expect(w.find('[data-testid="debug-exec-config"]').exists()).toBe(true)
    expect(w.find('[data-testid="debug-exec-config"]').text()).toContain('SIT 标准')
    expect(w.find('[data-testid="debug-credential-source"]').exists()).toBe(false)
    expect(w.find('[data-testid="debug-check"]').exists()).toBe(false)
    expect(w.find('[data-testid="debug-preview"]').exists()).toBe(false)
    expect(listExecConfigs).toHaveBeenCalledTimes(1)
    expect(listRunSchemes).not.toHaveBeenCalled()
    expect(previewEffectiveConfig).not.toHaveBeenCalled()
    expect(precheckRun).not.toHaveBeenCalled()
    w.unmount()
  })

  it('已保存:摘要 = 生效配置由谁定 · 实际环境 · 池 · 系统数;选择器列项目配置与我的配置;通过时检查键写「检查通过」', async () => {
    const { w } = await mountBar()
    await wait()
    expect(w.find('[data-testid="debug-summary"]').text())
      .toBe('跟随项目默认 · SIT 标准 · 实际环境 SIT · 个人池 · 1 个系统')
    const picker = w.find('[data-testid="debug-exec-config"]')
    expect(picker.text()).toContain('SIT 标准')
    expect(picker.text()).toContain('我的回归')
    expect(w.find('[data-testid="debug-check"]').text()).toBe('检查通过')
    expect(w.find('[data-testid="debug-credential-source"]').exists()).toBe(true)
    w.unmount()
  })

  it('场景不在普通项目里:没有凭证来源下拉', async () => {
    const { w } = await mountBar({ pid: null })
    await wait()
    expect(w.find('[data-testid="debug-credential-source"]').exists()).toBe(false)
    expect(w.find('[data-testid="debug-summary"]').text()).toContain('个人池')
    w.unmount()
  })

  it('有未保存的改动:标「保存后更新」;结论还在,但不当成最新的', async () => {
    const { w, state } = await mountBar()
    await wait()
    state.dirty = true
    await flushPromises()
    expect(w.find('[data-testid="debug-stale"]').text()).toContain('保存后更新')
    expect(w.find('[data-testid="debug-check"]').classes()).toContain('muted')
    w.unmount()
  })
})

describe('ComposerDebugBar · 改条件', () => {
  it('选一套执行配置 / 换凭证来源:预览与预检按新条件重取(与取数同一份)', async () => {
    const { w, debug } = await mountBar()
    await wait()
    await w.find('[data-testid="debug-exec-config"]').setValue('3')
    await wait()
    expect(vi.mocked(previewEffectiveConfig).mock.calls.at(-1)![0]).toMatchObject({ execConfigId: 3 })
    expect(vi.mocked(precheckRun).mock.calls.at(-1)![0][0]).toMatchObject({ execConfigId: 3 })
    expect(debug.queryParams.value).toMatchObject({ execConfigId: 3 })

    await w.find('[data-testid="debug-credential-source"]').setValue('project')
    await wait()
    expect(vi.mocked(previewEffectiveConfig).mock.calls.at(-1)![0]).toMatchObject({ credentialSource: 'project' })
    expect(w.find('[data-testid="debug-summary"]').text()).toContain('项目池')
    w.unmount()
  })

  it('换了条件:旧的摘要与「检查通过」立刻撤下,写「检查中…」;新结论回来才恢复(新条件旁边不放旧结论)', async () => {
    const { w } = await mountBar()
    await wait()
    expect(w.find('[data-testid="debug-summary"]').text()).toContain('个人池')
    expect(w.find('[data-testid="debug-check"]').text()).toBe('检查通过')
    let releasePreview!: (v: EffectiveConfigPreview) => void
    let releaseCheck!: (v: PrecheckResult[]) => void
    vi.mocked(previewEffectiveConfig).mockReturnValueOnce(
      new Promise<EffectiveConfigPreview>((r) => { releasePreview = r }))
    vi.mocked(precheckRun).mockReturnValueOnce(
      new Promise<PrecheckResult[]>((r) => { releaseCheck = r }))

    await w.find('[data-testid="debug-credential-source"]').setValue('project')
    await flushPromises()                                         // 监听已跑;防抖还没到
    expect(w.find('[data-testid="debug-summary"]').text()).toBe('检查中…')
    const check = w.find('[data-testid="debug-check"]')
    expect(check.text()).toBe('检查中…')
    expect(check.classes()).not.toContain('ok')                   // 没有结论,不点绿
    expect((w.find('[data-testid="debug-preview"]').element as HTMLButtonElement).disabled).toBe(true)
    await wait()                                                  // 新请求已发、在途:还是「检查中…」
    expect(w.find('[data-testid="debug-check"]').text()).toBe('检查中…')

    releasePreview(PREVIEW)
    releaseCheck([PASS] as never)
    await flushPromises()
    expect(w.find('[data-testid="debug-summary"]').text()).toContain('项目池')
    expect(w.find('[data-testid="debug-check"]').text()).toBe('检查通过')
    w.unmount()
  })

  it('「生效明细」:交给宿主打开弹层(入参与这里的预览同一份)', async () => {
    const { w, onPreview } = await mountBar()
    await wait()
    await w.find('[data-testid="debug-preview"]').trigger('click')
    expect(onPreview).toHaveBeenCalledTimes(1)
    w.unmount()
  })
})

describe('ComposerDebugBar · 检查与就地补齐', () => {
  it('预检有参与者缺口:检查键写「检查 1」,展开逐行列出;「就地补齐」打开抽屉,选中的条目进调试期的调整', async () => {
    vi.mocked(precheckRun).mockResolvedValue([GAP])
    const { w, debug } = await mountBar()
    await wait()
    expect(w.find('[data-testid="debug-check"]').text()).toBe('检查 1')
    expect(w.find('[data-testid="debug-lines"]').exists()).toBe(false)
    await w.find('[data-testid="debug-check"]').trigger('click')
    const line = w.find('[data-testid="debug-line-participants"]')
    expect(line.text()).toContain('制单人(maker)× b0-svc')
    expect(line.text()).toContain('调试期间使用')
    expect(line.text()).not.toContain('仅本次使用')

    await w.find('[data-testid="debug-line-act-participants"]').trigger('click')
    await flushPromises()
    expect(text('[data-testid="pad-title"]')).toBe('补齐参与者')
    expect(text('[data-testid="pad-apply"]')).toBe('调试期间使用')
    expect(text('[data-testid="pad-hint"]')).toContain('当前场景的编辑期间保留')
    ;(q('[data-testid="pad-pick-qa-temp"]') as HTMLElement).click()
    await flushPromises()
    ;(q('[data-testid="pad-apply"]') as HTMLElement).click()
    await flushPromises()
    expect(debug.conditions.overrides).toEqual([{ key: 'maker', service: SVC, identity: 'qa-temp' }])
    expect(q('[data-testid="pad-sheet"]')).toBeNull()
    expect(w.find('[data-testid="debug-overrides"]').text()).toContain('调试调整 1 项')
    await wait()
    expect(vi.mocked(precheckRun).mock.calls.at(-1)![0][0]).toMatchObject({
      participantOverrides: [{ key: 'maker', service: SVC, identity: 'qa-temp' }],
    })

    await w.find('[data-testid="debug-overrides-restore-all"]').trigger('click')
    expect(debug.conditions.overrides).toEqual([])
    expect(w.find('[data-testid="debug-overrides"]').exists()).toBe(false)
    w.unmount()
  })

  it('另存为执行配置(2026-12-25 小件):抽屉里选了条目点另存 → 配套弹窗带解析出来的那一套;调试期的调整不被写进场景', async () => {
    vi.mocked(precheckRun).mockResolvedValue([GAP])
    const { w } = await mountBar()
    await wait()
    await w.find('[data-testid="debug-check"]').trigger('click')
    await w.find('[data-testid="debug-line-act-participants"]').trigger('click')
    await flushPromises()
    // 底 = 生效预览解析出来的那一套(#9 SIT 标准):抽屉出另存键
    expect(q('[data-testid="pad-save-as"]')!.textContent).toContain('另存为执行配置')
    ;(q('[data-testid="pad-pick-qa-temp"]') as HTMLElement).click()
    await flushPromises()
    ;(q('[data-testid="pad-save-as"]') as HTMLElement).click()
    await flushPromises()
    expect(document.body.textContent).toMatch(/另存为(个人)?执行配置/)   // 标题随项目种类在两种之间切(自评审整改)
    expect(q('[data-testid="ecsa-item-base"]')!.textContent).toContain('SIT 标准')
    expect(q('[data-testid="ecsa-item-overrides"]')!.textContent).toContain(`maker × ${SVC} → qa-temp`)
    w.unmount()
  })

  it('通过时展开:写明「检查通过 —— 按这份条件发起会被放行」', async () => {
    const { w } = await mountBar()
    await wait()
    await w.find('[data-testid="debug-check"]').trigger('click')
    expect(w.find('[data-testid="debug-lines-pass"]').text()).toContain('发起会被放行')
    w.unmount()
  })

  it('场景没有运行方案:检查键如实写「未预检」且不可点,摘要照出', async () => {
    vi.mocked(listRunSchemes).mockResolvedValue([])
    const { w } = await mountBar()
    await wait()
    const btn = w.find('[data-testid="debug-check"]')
    expect(btn.text()).toBe('未预检(没有运行方案)')
    expect((btn.element as HTMLButtonElement).disabled).toBe(true)
    expect(precheckRun).not.toHaveBeenCalled()
    expect(w.find('[data-testid="debug-summary"]').text()).toContain('1 个系统')
    w.unmount()
  })
})

describe('ComposerDebugBar · 读失败与不再适用', () => {
  it('预览读失败:错误条带码与话,给「重试」;检查键点红', async () => {
    const { w } = await mountBar()
    vi.mocked(previewEffectiveConfig).mockRejectedValueOnce(
      new Error('预览读不到'))
    await wait()                                         // 第一轮:预览被拒、预检照常
    expect(w.find('[data-testid="debug-error"]').text()).toContain('预览读不到')
    expect(w.find('[data-testid="debug-summary"]').text()).toContain('生效预览读不到')
    expect(w.find('[data-testid="debug-retry"]').exists()).toBe(true)
    expect(w.find('[data-testid="debug-check"]').classes()).toContain('bad')
    vi.mocked(previewEffectiveConfig).mockResolvedValueOnce(PREVIEW)
    await w.find('[data-testid="debug-retry"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="debug-error"]').exists()).toBe(false)
    w.unmount()
  })

  it('预检读失败:检查键写「检查失败」并点红 —— 不显示「检查通过」;重试拿到结果才恢复(评审 P2-01)', async () => {
    vi.mocked(precheckRun).mockRejectedValueOnce(new Error('预检 offline'))
    const { w } = await mountBar()
    await wait()
    const btn = w.find('[data-testid="debug-check"]')
    expect(btn.text()).toBe('检查失败')
    expect(btn.classes()).toContain('bad')
    expect(w.find('[data-testid="debug-error"]').text()).toContain('预检 offline')
    expect(w.find('[data-testid="debug-retry"]').exists()).toBe(true)
    await w.find('[data-testid="debug-retry"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="debug-check"]').text()).toBe('检查通过')
    w.unmount()
  })

  it('调试调整不再适用(预览 409 participant_override_invalid):给「恢复全部调试调整」', async () => {
    const { debug, w } = await mountBar()
    await wait()
    debug.setOverride('maker', SVC, 'qa-gone')
    vi.mocked(previewEffectiveConfig).mockResolvedValueOnce(PREVIEW)
    await wait()
    const { ApiError } = await import('@/api/httpError')
    vi.mocked(previewEffectiveConfig).mockRejectedValueOnce(
      new ApiError(409, 'participant_override_invalid', '指定的身份条目已不存在'))
    await debug.refresh()
    await flushPromises()
    expect(w.find('[data-testid="debug-error"]').text()).toContain('已不存在')
    await w.find('[data-testid="debug-error-restore"]').trigger('click')
    expect(debug.conditions.overrides).toEqual([])
    w.unmount()
  })
})

describe('ComposerDebugBar — 执行配置的初值是项目工作选择(改造计划 S06;台账 §3.197)', () => {
  // 切换工作选择只在项目页顶栏;这里的改选是本次编辑期间的临时改选,不写回,改选过
  // 给「恢复工作选择」。选项:项目配置 9(SIT 标准,项目默认)/ 我的配置 3(我的回归)。
  const pickerValue = (w: VueWrapper) =>
    (w.find('[data-testid="debug-exec-config"]').element as HTMLSelectElement).value

  it('初值 = 工作选择;没改选不出「恢复工作选择」', async () => {
    const { w, debug, state } = await mountBar({ working: '9' })
    expect(pickerValue(w)).toBe('9')
    expect(debug.conditions.execChoice).toBe('9')
    expect(w.find('[data-testid="debug-exec-restore"]').exists()).toBe(false)
    expect(state.working, '宿主给的工作选择没被这里改').toBe('9')
    w.unmount()
  })

  it('改选 → 走 composable 的 setExecChoice(记成临时改选)、出「恢复工作选择」;点它回到工作选择', async () => {
    const { w, debug, state } = await mountBar({ working: '9' })
    await w.find('[data-testid="debug-exec-config"]').setValue('3')
    expect(debug.conditions.execChoice).toBe('3')
    expect(debug.execOverridden.value).toBe(true)
    expect(state.working, '不写回工作选择').toBe('9')
    const restore = w.find('[data-testid="debug-exec-restore"]')
    expect(restore.exists()).toBe(true)
    expect(restore.text()).toBe('恢复工作选择')
    await restore.trigger('click')
    expect(debug.conditions.execChoice).toBe('9')
    expect(debug.execOverridden.value).toBe(false)
    expect(w.find('[data-testid="debug-exec-restore"]').exists()).toBe(false)
    w.unmount()
  })

  it('改选成与工作选择相同的值不算改选,恢复键不出;工作选择在别处变了而这里没改过 → 跟着走', async () => {
    const { w, debug, state } = await mountBar({ working: '9' })
    await w.find('[data-testid="debug-exec-config"]').setValue('9')
    expect(debug.execOverridden.value).toBe(false)
    expect(w.find('[data-testid="debug-exec-restore"]').exists()).toBe(false)
    state.working = '3'
    await flushPromises()
    expect(pickerValue(w)).toBe('3')
    state.working = '9'
    await flushPromises()
    expect(pickerValue(w)).toBe('9')
    w.unmount()
  })
})

describe('ComposerDebugBar — 切换执行配置前先看哪些调整会失效(改造计划 S09 评审项;收敛稿 §2.3;台账 §3.201)', () => {
  // 收敛稿:先展示将失效的调整,确认切换后清理并复检,取消保持原值。试算 = 调试条件的
  // 预检入参只换配置的两个键。选项:项目配置 9(SIT 标准)/ 我的配置 3(我的回归)
  const pickerValue = (w: VueWrapper) =>
    (w.find('[data-testid="debug-exec-config"]').element as HTMLSelectElement).value
  const TEMP = { key: 'maker', service: SVC, identity: 'qa-temp' }
  /** 试算(入参里带着那一格调整)= 新配置圈外有 qa-temp;正式的预检照旧通过 */
  function circledOutOnProbe() {
    vi.mocked(precheckRun).mockImplementation(async ([item]) => ([
      item.participantOverrides?.length ? { ...PASS, notCircled: ['qa-temp'] } as unknown as PrecheckResult : PASS,
    ]))
  }

  it('有调试调整、新配置圈外有其中的条目:先问(写配置名与那一项);确认 → 改选、只清掉失效的那项', async () => {
    const { w, debug } = await mountBar({ working: '9' })
    await wait()
    debug.setOverride('maker', SVC, 'qa-temp')
    await wait()
    vi.mocked(precheckRun).mockClear()
    circledOutOnProbe()
    confirmMock.mockClear()
    await w.find('[data-testid="debug-exec-config"]').setValue('3')
    await flushPromises()
    expect(confirmMock).toHaveBeenCalledTimes(1)
    const [message, title] = confirmMock.mock.calls[0]
    expect(message).toContain('我的回归')
    expect(message).toContain(`maker × ${SVC} → qa-temp`)
    expect(title).toBe('切换执行配置')
    // 试算入参:新配置 + 现有的调整
    const probe = vi.mocked(precheckRun).mock.calls[0][0][0] as PrecheckItem
    expect(probe).toMatchObject({ execConfigId: 3, participantOverrides: [TEMP] })
    expect(pickerValue(w)).toBe('3')
    expect(debug.conditions.execChoice).toBe('3')
    expect(debug.conditions.overrides).toEqual([])
    w.unmount()
  })

  it('取消:保持原来的配置与调整;没有调试调整:直接切,不问', async () => {
    const { w, debug } = await mountBar({ working: '9' })
    await wait()
    debug.setOverride('maker', SVC, 'qa-temp')
    await wait()
    circledOutOnProbe()
    confirmMock.mockClear()
    confirmMock.mockResolvedValueOnce(false)
    await w.find('[data-testid="debug-exec-config"]').setValue('3')
    await flushPromises()
    expect(confirmMock).toHaveBeenCalledTimes(1)
    expect(pickerValue(w)).toBe('9')
    expect(debug.conditions.overrides).toEqual([TEMP])

    // 撤掉调整之后:直接切
    debug.restoreOverride('maker', SVC)
    await wait()
    confirmMock.mockClear()
    vi.mocked(precheckRun).mockClear()
    await w.find('[data-testid="debug-exec-config"]').setValue('3')
    await flushPromises()
    expect(pickerValue(w)).toBe('3')
    expect(confirmMock).not.toHaveBeenCalled()
    w.unmount()
  })
})
