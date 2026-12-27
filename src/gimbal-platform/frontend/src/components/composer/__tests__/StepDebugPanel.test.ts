/**
 * StepDebugPanel —— 画布「当前步骤」里的账户行与「检查此步」(第三步第三片 · 画布;
 * 页面稿 P08;台账 §3.154)。用真的 useComposerDebug(接口 mock):
 * - 未保存:说「保存场景后可检查」,不出调整键;
 * - 账户行 = 身份条目 · 账户;缺口写「未匹配」;执行人是参与者时才有补齐 / 临时调整;
 * - 「检查此步」逐项列出(身份 → 账户 → 环境 → 地址),缺口那一项带补齐键;
 * - 抽屉是共用件:选中的条目进调试期的调整(不改执行配置);换一个 / 恢复 / 抽屉里恢复。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { defineComponent, h, reactive } from 'vue'
import StepDebugPanel from '@/components/composer/StepDebugPanel.vue'
import { useComposerDebug } from '@/composables/useComposerDebug'
import type { EffectiveConfigPreview, PreviewParticipant } from '@/api/runs'
import type { StepView } from '@/types/plate'

vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: vi.fn(), listProjectExecConfigs: vi.fn(),
  // 另存弹窗引的这两个:本文件只开弹窗不确认,给桩防缺出口
  getExecConfig: vi.fn(), createExecConfig: vi.fn(),
}))
vi.mock('@/api/environments', () => ({ listEnvironments: vi.fn() }))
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
const STEP = { call: { service: SVC } } as unknown as StepView

const previewWith = (partRow: Record<string, unknown>): EffectiveConfigPreview => ({
  env: { environmentId: 1, environmentSource: 'identity' },
  services: { [SVC]: { url: 'http://b0-deploy', source: 'alias' } },
  auths: {}, missingAuths: [], carry: {}, carryDefaults: {},
  participants: [{
    key: 'maker', display: '制单人', service: SVC, label: LABEL, steps: [1], hooks: [], ...partRow,
  } as unknown as PreviewParticipant],
})
const MAPPED = previewWith({
  identity: 'qa-a', source: 'exec_config',
  account: { id: 11, username: 'maker01', envId: 1, isDefault: false },
})
const account = { id: 11, username: 'maker01', envId: 1, isDefault: false }

type Harness = { w: VueWrapper; debug: ReturnType<typeof useComposerDebug> }
async function mountPanel(opts: { sid?: string | null; identity?: string | null } = {}): Promise<Harness> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }],
  })
  await router.push('/')
  await router.isReady()
  let debug!: ReturnType<typeof useComposerDebug>
  const Parent = defineComponent({
    setup() {
      const state = reactive({
        sid: opts.sid === undefined ? 'sc-1' : opts.sid, pid: 7 as number | null,
        stamp: 1, dirty: false,
        participants: [{ key: 'maker', display: '制单人', services: { [SVC]: LABEL } }],
      })
      debug = useComposerDebug({
        scenarioId: () => state.sid, projectId: () => state.pid,
        participants: () => state.participants,
        savedStamp: () => state.stamp, dirty: () => state.dirty,
      })
      return () => h(StepDebugPanel, {
        debug, step: STEP, stepIndex: 0,
        identity: opts.identity === undefined ? LABEL : opts.identity,
        scenarioId: state.sid, scenarioName: '下单', projectId: state.pid,
      })
    },
  })
  const w = mount(Parent, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  await wait()
  return { w, debug }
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
    poolAccounts: [],
  })
  vi.mocked(listExecConfigs).mockReset().mockResolvedValue([] as never)
  vi.mocked(listProjectExecConfigs).mockReset().mockResolvedValue([] as never)
  vi.mocked(listEnvironments).mockReset().mockResolvedValue([{ id: 1, name: 'SIT' }] as never)
  vi.mocked(listRunSchemes).mockReset().mockResolvedValue([{
    schemeId: 'rs-1', name: '默认', isDefault: true, dataSetSelection: [], injectionEntryIds: [],
    serviceBindings: {}, options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
  }] as never)
  vi.mocked(previewEffectiveConfig).mockReset().mockResolvedValue(MAPPED)
  vi.mocked(precheckRun).mockReset().mockResolvedValue([{ scenarioId: 'sc-1', schemeId: 'rs-1',
    found: true, schemeFound: true, schemeValid: true, deadDatasetIds: [], danglingEntryIds: [],
    unboundServices: [], missingAuths: [] }] as never)
})

describe('StepDebugPanel · 账户行', () => {
  it('未保存:说「保存场景后可检查」,不出调整键;「检查此步」不可点', async () => {
    const { w } = await mountPanel({ sid: null })
    expect(w.find('[data-testid="step-account"]').text()).toBe('保存场景后可检查')
    expect(w.find('[data-testid="step-account-adjust"]').exists()).toBe(false)
    expect((w.find('[data-testid="step-check"]').element as HTMLButtonElement).disabled).toBe(true)
    w.unmount()
  })

  it('映射到条目并取到账户:身份条目 · 账户;调整键写「临时调整」,没有恢复键', async () => {
    const { w } = await mountPanel()
    expect(w.find('[data-testid="step-account"]').text()).toBe('qa-a · maker01')
    expect(w.find('[data-testid="step-account-adjust"]').text()).toBe('临时调整')
    expect(w.find('[data-testid="step-account-restore"]').exists()).toBe(false)
    w.unmount()
  })

  it('缺口:账户行写「未匹配」,键写「补齐」', async () => {
    vi.mocked(previewEffectiveConfig).mockResolvedValue(
      previewWith({ identity: null, source: null, account: null }))
    const { w } = await mountPanel()
    expect(w.find('[data-testid="step-account"]').text()).toBe('未匹配')
    expect(w.find('[data-testid="step-account-adjust"]').text()).toBe('补齐')
    w.unmount()
  })

  it('映射到了条目、取不到账户:身份算数、账户如实写;调试期临时过的另有「恢复」', async () => {
    vi.mocked(previewEffectiveConfig).mockResolvedValue(previewWith({
      identity: 'qa-temp', source: 'request_override', originalIdentity: 'qa-a', account: null,
    }))
    const { w, debug } = await mountPanel()
    expect(w.find('[data-testid="step-account"]').text()).toBe('qa-temp · 取不到账户')
    // 预览里是临时指定的、但这一份调试条件里还没有这一条(比如刷新之前的旧结论):不出恢复键
    expect(w.find('[data-testid="step-account-restore"]').exists()).toBe(false)
    debug.setOverride('maker', SVC, 'qa-temp')
    await flushPromises()
    // 设了调试期的调整:旧结论立刻作废 —— 这一小段「还不知道」里账户行写「—」,
    // 键是「换一个」(手里有一条可以改、可以恢复),不闪成「补齐」(台账 §3.156)
    expect(w.find('[data-testid="step-account"]').text()).toBe('—')
    expect(w.find('[data-testid="step-account-adjust"]').text()).toBe('换一个')
    await w.find('[data-testid="step-account-restore"]').trigger('click')
    expect(debug.conditions.overrides).toEqual([])
    w.unmount()
  })

  it('预览还没有回来(条件刚变):账户行写「—」、键写「临时调整」—— 「还不知道」不显示成缺口', async () => {
    let release!: (v: EffectiveConfigPreview) => void
    vi.mocked(previewEffectiveConfig).mockReturnValue(
      new Promise<EffectiveConfigPreview>((r) => { release = r }))
    const { w } = await mountPanel()                      // 首轮请求已发、在途
    expect(w.find('[data-testid="step-account"]').text()).toBe('—')
    expect(w.find('[data-testid="step-account-adjust"]').text()).toBe('临时调整')
    expect(w.find('[data-testid="step-account-restore"]').exists()).toBe(false)
    release(MAPPED)
    await flushPromises()
    expect(w.find('[data-testid="step-account"]').text()).toBe('qa-a · maker01')
    expect(w.find('[data-testid="step-account-adjust"]').text()).toBe('临时调整')
    w.unmount()
  })

  it('步骤直引的条目(不是参与者):账户行照出,没有调整键(抽屉只对参与者)', async () => {
    vi.mocked(previewEffectiveConfig).mockResolvedValue({
      ...MAPPED, participants: [],
      auths: { 'qa-direct': { bindingId: 5, system: SVC, envId: 1, isDefault: false, username: 'u5' } },
    })
    const { w } = await mountPanel({ identity: 'qa-direct' })
    expect(w.find('[data-testid="step-account"]').text()).toBe('qa-direct · u5')
    expect(w.find('[data-testid="step-account-adjust"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('StepDebugPanel · 检查此步', () => {
  it('逐项列出身份 → 账户 → 环境 → 地址;缺口那一项带补齐键,其余不带', async () => {
    vi.mocked(previewEffectiveConfig).mockResolvedValue(
      previewWith({ identity: null, source: null, account: null }))
    const { w } = await mountPanel()
    await w.find('[data-testid="step-check"]').trigger('click')
    // 缺口没有账户那一项:身份(缺)→ 环境 → 地址
    const items = w.findAll('[data-testid^="step-check-item-"]')
    expect(items).toHaveLength(3)
    expect(items[0]!.classes()).toContain('gap')
    expect(items[0]!.text()).toContain('未匹配身份条目')
    expect(items[0]!.find('[data-testid="step-check-fix"]').exists()).toBe(true)
    expect(items[1]!.text()).toContain('环境 SIT')
    expect(items[2]!.text()).toContain('地址 http://b0-deploy')
    expect(items[1]!.find('[data-testid="step-check-fix"]').exists()).toBe(false)
    w.unmount()
  })

  it('点补齐 → 抽屉(共用件,键写「调试期间使用」)→ 选中条目进调试期的调整,抽屉关上', async () => {
    vi.mocked(previewEffectiveConfig).mockResolvedValue(
      previewWith({ identity: null, source: null, account: null }))
    const { w, debug } = await mountPanel()
    await w.find('[data-testid="step-account-adjust"]').trigger('click')
    await flushPromises()
    expect(text('[data-testid="pad-title"]')).toBe('补齐参与者')
    expect(text('[data-testid="pad-apply"]')).toBe('调试期间使用')
    ;(q('[data-testid="pad-pick-qa-temp"]') as HTMLElement).click()
    await flushPromises()
    ;(q('[data-testid="pad-apply"]') as HTMLElement).click()
    await flushPromises()
    expect(debug.conditions.overrides).toEqual([{ key: 'maker', service: SVC, identity: 'qa-temp' }])
    expect(q('[data-testid="pad-sheet"]')).toBeNull()
    w.unmount()
  })

  it('另存为执行配置(2026-12-25 小件):底算得出时抽屉出键,点了开配套弹窗(调试期的调整不被写进场景)', async () => {
    vi.mocked(previewEffectiveConfig).mockResolvedValue({
      ...previewWith({ identity: null, source: null, account: null }),
      execConfigId: 9, execConfigSource: 'project_default',
    } as never)
    vi.mocked(listProjectExecConfigs).mockResolvedValue([
      { id: 9, name: 'SIT 标准', isDefault: true, revision: 1, systems: [] }] as never)
    const { w } = await mountPanel()
    await w.find('[data-testid="step-account-adjust"]').trigger('click')
    await flushPromises()
    expect(q('[data-testid="pad-save-as"]')).not.toBeNull()
    ;(q('[data-testid="pad-pick-qa-temp"]') as HTMLElement).click()
    await flushPromises()
    ;(q('[data-testid="pad-save-as"]') as HTMLElement).click()
    await flushPromises()
    expect(document.body.textContent).toMatch(/另存为(个人)?执行配置/)   // 标题随项目种类在两种之间切(自评审整改)
    expect(q('[data-testid="ecsa-item-base"]')!.textContent).toContain('SIT 标准')
    w.unmount()
  })

  it('调试期临时过的那一格再打开抽屉点「恢复」:这一条的调整去掉', async () => {
    const { w, debug } = await mountPanel()
    // 设了调试期的调整:生效预览按新条件回来(这一格是临时指定的、带原条目)
    vi.mocked(previewEffectiveConfig).mockResolvedValue(previewWith({
      identity: 'qa-temp', source: 'request_override', originalIdentity: 'qa-a', account,
    }))
    debug.setOverride('maker', SVC, 'qa-temp')
    await wait()
    expect(w.find('[data-testid="step-account"]').text()).toBe('qa-temp · maker01')
    await w.find('[data-testid="step-account-adjust"]').trigger('click')
    await flushPromises()
    expect(text('[data-testid="pad-current"]')).toBe('本次临时指定:qa-temp(执行配置里是 qa-a)')
    ;(q('[data-testid="pad-restore"]') as HTMLElement).click()
    await flushPromises()
    expect(debug.conditions.overrides).toEqual([])
    expect(q('[data-testid="pad-sheet"]')).toBeNull()
    w.unmount()
  })
})
