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
import { defineComponent, h, nextTick, reactive } from 'vue'
import ParticipantAdjustDrawer from '@/components/runs/ParticipantAdjustDrawer.vue'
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
vi.mock('@/api/accountCombos', () => ({ listAccountCombos: vi.fn() }))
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
import { listAccountCombos } from '@/api/accountCombos'
import { labelOwners } from '@/utils/participants'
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
async function mountPanel(opts: {
  sid?: string | null; identity?: string | null
  /** 改造计划 S08:当前配置与组合(草稿未保存时的本地结论按它说) */
  cfg?: unknown[]; combos?: unknown[]; participants?: { key: string; display: string; services: Record<string, string> }[]
} = {}): Promise<Harness> {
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
        participants: opts.participants ?? [{ key: 'maker', display: '制单人', services: { [SVC]: LABEL } }],
      })
      if (opts.cfg) vi.mocked(listProjectExecConfigs).mockResolvedValue(opts.cfg as never)
      if (opts.combos) vi.mocked(listAccountCombos).mockResolvedValue(opts.combos as never)
      debug = useComposerDebug({
        scenarioId: () => state.sid, projectId: () => state.pid,
        participants: () => state.participants,
        savedStamp: () => state.stamp, dirty: () => state.dirty,
      })
      return () => h(StepDebugPanel, {
        debug, step: STEP, stepIndex: 0,
        identity: opts.identity === undefined ? LABEL : opts.identity,
        participant: labelOwners(state.participants).get(opts.identity === undefined ? LABEL : (opts.identity ?? '')) ?? null,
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
  vi.mocked(listAccountCombos).mockReset().mockResolvedValue([])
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
  it('未保存:不出调整键;「检查此步」不可点;账户行只说本地结论(没有当前配置 → 如实写),不说账户', async () => {
    const { w } = await mountPanel({ sid: null })
    expect(w.find('[data-testid="step-account"]').text()).toContain('没有当前配置')
    expect(w.find('[data-testid="step-account"]').text()).toContain('保存后复核')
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

describe('StepDebugPanel · 抽屉带这次生效的配置选择(改造计划 S09;台账 §3.200)', () => {
  it('候选请求带调试条件里的配置选择与方案号(后端据此认圈定);选了别的配置重取;「现状」带这一格实际取到的账户', async () => {
    const { w, debug } = await mountPanel()
    // 调试条件的初值是跟随(project_default 压过方案固定);方案号 = 默认方案。
    // 改了条件要等新一轮预览回来(旧结论已作废)
    debug.conditions.execChoice = 'project_default'
    await wait()
    await flushPromises()
    await w.get('[data-testid="step-account-adjust"]').trigger('click')
    await flushPromises()
    expect(candidatesMock.mock.calls.at(-1)![0]).toMatchObject({
      scenarioId: 'sc-1', key: 'maker', service: SVC, execConfigMode: 'project_default', schemeId: 'rs-1',
    })
    const drawer = w.findComponent(ParticipantAdjustDrawer)
    expect(drawer.props('current')).toMatchObject({
      identity: 'qa-a', account: { username: 'maker01', envId: 1 },
    })
    debug.conditions.execChoice = '9'
    await nextTick()
    await flushPromises()
    expect(candidatesMock.mock.calls.at(-1)![0]).toMatchObject({ execConfigId: 9, schemeId: 'rs-1' })
    expect(candidatesMock).toHaveBeenCalledTimes(2)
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

describe('StepDebugPanel · 草稿未保存的本地结论(改造计划 S08;台账 §3.199)', () => {
  const CFG = {
    id: 9, name: 'SIT 标准', isDefault: true, revision: 1, systems: [
      { service: SVC, bindings: {}, carryOverrides: {}, participants: { maker: 'qa-a' } },
      { service: 'b0-ref', bindings: {}, carryOverrides: {}, mode: 'reference' as const, comboRef: 2, overrides: {} },
    ],
  }
  const CLERK = { key: 'clerk', display: '制单员', services: { [SVC]: 'p-clerk-b0-svc' } }
  const REF_CLERK = { key: 'clerk', display: '制单员', services: { 'b0-ref': 'p-clerk-b0-ref' } }
  const COMBO = {
    id: 2, projectId: 7, name: '组合 2', description: '', isDefault: false, revision: 1,
    referenceCount: 1, kind: 'participant', system: 'fin',
    entries: [{ service: 'b0-ref', participants: { clerk: 'qa-c' } }],
  }

  it('参与者那一格在当前配置里有映射:写「配置里指向哪个条目 · 保存后复核账户与登录」,不说账户;不出调整键、「检查此步」仍不可点', async () => {
    const { w } = await mountPanel({ sid: null, cfg: [CFG] })
    const account = w.get('[data-testid="step-account"]')
    expect(account.text()).toBe('配置「SIT 标准」里指向 qa-a · 保存后复核账户与登录')
    expect(account.classes()).not.toContain('gap')
    expect(account.text()).not.toContain('maker01')
    expect(w.find('[data-testid="step-account-adjust"]').exists()).toBe(false)
    expect((w.find('[data-testid="step-check"]').element as HTMLButtonElement).disabled).toBe(true)
    w.unmount()
  })

  it('当前配置里没有这一格:如实写、缺口色调;不说「未匹配」(那是保存后按调试条件解析才有的结论)', async () => {
    const { w } = await mountPanel({ sid: null, cfg: [CFG], participants: [CLERK], identity: 'p-clerk-b0-svc' })
    const account = w.get('[data-testid="step-account"]')
    expect(account.text()).toContain('当前配置里没有这一格')
    expect(account.text()).toContain('保存后复核')
    expect(account.classes()).toContain('gap')
    expect(account.text()).not.toContain('未匹配')
    w.unmount()
  })

  it('步骤直引的条目(不是参与者):仍是「保存场景后可检查」;没有当前配置:如实写、不冒充「没有这一格」', async () => {
    const direct = await mountPanel({ sid: null, cfg: [CFG], identity: 'qa-direct' })
    expect(direct.w.find('[data-testid="step-account"]').text()).toBe('保存场景后可检查')
    direct.w.unmount()
    const none = await mountPanel({ sid: null, cfg: [] })   // 显式清掉上一段留下的清单
    const account = none.w.get('[data-testid="step-account"]')
    expect(account.text()).toContain('没有当前配置')
    expect(account.text()).not.toContain('没有这一格')
    expect(account.classes()).toContain('gap')
    none.w.unmount()
  })

  it('引用的参与者组合读不到:本地不下结论(保存后复核),不冒充「没有这一格」;组合读得到时按组合里的映射说', async () => {
    const missing = await mountPanel({ sid: null, cfg: [CFG], participants: [REF_CLERK], identity: 'p-clerk-b0-ref' })
    const account = missing.w.get('[data-testid="step-account"]')
    expect(account.text()).toContain('引用的参与者组合读不到')
    expect(account.classes()).toContain('gap')
    missing.w.unmount()
    const ok = await mountPanel({ sid: null, cfg: [CFG], combos: [COMBO], participants: [REF_CLERK], identity: 'p-clerk-b0-ref' })
    expect(ok.w.get('[data-testid="step-account"]').text()).toBe('配置「SIT 标准」里指向 qa-c · 保存后复核账户与登录')
    ok.w.unmount()
  })
})
