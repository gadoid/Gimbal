/** useComposerDebug —— 编排页的调试条件(第三步第三片 · 画布;台账 §3.154):
 *  条件 → 生效预览 + 预检(只认已保存的那一份)→ 摘要 / 结论条 / 逐步结论;
 *  调试期的临时调整可恢复、换场景即清;取数、预览、预检带同一份条件 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { nextTick, reactive } from 'vue'
import { useComposerDebug } from '@/composables/useComposerDebug'
import { ApiError } from '@/api/http'
import type { EffectiveConfigPreview } from '@/api/runs'
import type { PrecheckResult, SchemeV2 } from '@/api/scenario-composer'

vi.mock('@/api/execConfigs', () => ({ listExecConfigs: vi.fn(), listProjectExecConfigs: vi.fn() }))
vi.mock('@/api/environments', () => ({ listEnvironments: vi.fn() }))
vi.mock('@/api/scenario-composer', () => ({ listRunSchemes: vi.fn(), precheckRun: vi.fn() }))
vi.mock('@/api/runs', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/runs')>()),
  previewEffectiveConfig: vi.fn(),
}))

import { listExecConfigs, listProjectExecConfigs } from '@/api/execConfigs'
import { listEnvironments } from '@/api/environments'
import { listRunSchemes, precheckRun } from '@/api/scenario-composer'
import { previewEffectiveConfig } from '@/api/runs'

/** 防抖 250ms 之后才发;等它一下 */
const wait = () => new Promise((r) => setTimeout(r, 330))

const SVC = 'b0-svc'
const LABEL = 'p-maker-b0-svc'
const DECL = [{ key: 'maker', display: '制单人', services: { [SVC]: LABEL } }]
const scheme = (over: Partial<SchemeV2> = {}): SchemeV2 => ({
  schemeId: 'rs-1', name: '默认', isDefault: true, dataSetSelection: [], injectionEntryIds: [],
  serviceBindings: { [SVC]: { alias: 'qa-a' } },
  options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
  ...over,
}) as SchemeV2
const PREVIEW: EffectiveConfigPreview = {
  env: { environmentId: 1, environmentSource: 'identity' },
  services: { [SVC]: { url: 'http://b0-deploy', source: 'alias' } },
  auths: {}, missingAuths: [], carry: {}, carryDefaults: {},
  execConfigId: 9, execConfigSource: 'project_default',
  participants: [{
    key: 'maker', display: '制单人', service: SVC, label: LABEL, steps: [1], hooks: [],
    identity: 'qa-a', source: 'exec_config',
    account: { id: 11, username: 'maker01', envId: 1, isDefault: false },
  }],
}
const PASS = {
  scenarioId: 'sc-1', schemeId: 'rs-1', found: true, schemeFound: true, schemeValid: true,
  deadDatasetIds: [], danglingEntryIds: [], unboundServices: [], missingAuths: [],
  projectMissingAuths: [], ambiguousAuths: [], projectAmbiguousAuths: [], loginMissing: [],
  notCircled: [], participantGaps: [],
} as unknown as PrecheckResult

function mk(init: { sid?: string | null; pid?: number | null } = {}) {
  const state = reactive({
    sid: 'sc-1' as string | null, pid: 7 as number | null, stamp: 1, dirty: false,
    participants: DECL, ...init,
  })
  const debug = useComposerDebug({
    scenarioId: () => state.sid,
    projectId: () => state.pid,
    participants: () => state.participants,
    savedStamp: () => state.stamp,
    dirty: () => state.dirty,
  })
  return { state, debug }
}

beforeEach(() => {
  vi.mocked(listExecConfigs).mockReset().mockResolvedValue([
    { id: 3, name: '我的回归', isDefault: false, revision: 1, systems: [] }] as never)
  vi.mocked(listProjectExecConfigs).mockReset().mockResolvedValue([
    { id: 9, name: 'SIT 标准', isDefault: true, revision: 1, systems: [] }] as never)
  vi.mocked(listEnvironments).mockReset().mockResolvedValue([
    { id: 1, name: 'SIT', description: '', lines: {}, owner_id: null, is_default: false }])
  vi.mocked(listRunSchemes).mockReset().mockResolvedValue([scheme()])
  vi.mocked(previewEffectiveConfig).mockReset().mockResolvedValue(PREVIEW)
  vi.mocked(precheckRun).mockReset().mockResolvedValue([PASS])
})

describe('useComposerDebug · 前提与清单', () => {
  it('未保存(没有稳定 scenarioId):不取清单、不发预览与预检 —— 后端无从解析', async () => {
    const { debug } = mk({ sid: null })
    await wait()
    expect(debug.ready.value).toBe(false)
    expect(listRunSchemes).not.toHaveBeenCalled()
    expect(previewEffectiveConfig).not.toHaveBeenCalled()
    expect(precheckRun).not.toHaveBeenCalled()
    expect(debug.previewBody.value).toBeNull()
    expect(debug.preview.value).toBeNull()
  })

  it('已保存:取个人配置、项目配置(场景在普通项目里)、方案表与环境;默认方案固定了配置时选择器带 pinned', async () => {
    vi.mocked(listRunSchemes).mockResolvedValue([
      scheme(), scheme({ schemeId: 'rs-0', isDefault: false, execConfigId: 3 }),
    ])
    const { debug } = mk()
    await wait()
    expect(debug.ready.value).toBe(true)
    expect(debug.poolAvailable.value).toBe(true)
    expect(debug.personalConfigs.value.map((c) => c.id)).toEqual([3])
    expect(debug.projectConfigs.value.map((c) => c.id)).toEqual([9])
    expect(debug.envNames.value).toEqual({ 1: 'SIT' })
    expect(debug.scheme.value?.schemeId).toBe('rs-1')         // 默认方案,不是首个
    expect(debug.pinned.value).toBeNull()
    void debug
  })

  it('默认方案排在后面也选它(不按首个)', async () => {
    vi.mocked(listRunSchemes).mockResolvedValue([scheme({ schemeId: 'rs-9', isDefault: false }), scheme()])
    const { debug } = mk()
    await wait()
    expect(debug.scheme.value?.schemeId).toBe('rs-1')
    expect(debug.pinned.value).toBeNull()
  })

  it('没有默认方案时回落首个(与后端 resolve_for_run 同一规则);首个固定了配置 → pinned 带名字', async () => {
    vi.mocked(listRunSchemes).mockResolvedValue([scheme({ execConfigId: 3 })])
    const { debug } = mk()
    await wait()
    expect(debug.scheme.value?.schemeId).toBe('rs-1')
    expect(debug.pinned.value).toEqual({ id: 3, name: '我的回归' })
  })

  it('场景不在普通项目里:没有项目凭证可选,清单也不取项目配置', async () => {
    const { debug } = mk({ pid: null })
    await wait()
    expect(debug.poolAvailable.value).toBe(false)
    expect(listProjectExecConfigs).not.toHaveBeenCalled()
    expect(vi.mocked(previewEffectiveConfig).mock.calls.at(-1)![0]).not.toHaveProperty('credentialSource')
  })
})

describe('useComposerDebug · 条件 → 预览 / 预检 / 取数同一份入参', () => {
  it('初始「跟随」:预览、预检、取数都不带执行配置的两个键;预览不带 serviceBindings(绑定按方案原值)', async () => {
    const { debug } = mk()
    await wait()
    expect(previewEffectiveConfig).toHaveBeenCalledTimes(1)
    expect(vi.mocked(previewEffectiveConfig).mock.calls[0][0]).toEqual({
      scenarioId: 'sc-1', schemeId: 'rs-1', credentialSource: 'personal',
    })
    expect(precheckRun).toHaveBeenCalledTimes(1)
    expect(vi.mocked(precheckRun).mock.calls[0][0][0]).toEqual({
      scenarioId: 'sc-1', schemeId: 'rs-1', credentialSource: 'personal',
    })
    expect(debug.queryParams.value).toEqual({ schemeId: 'rs-1', credentialSource: 'personal' })
  })

  it('选了执行配置 / 项目凭证:三处同步带', async () => {
    const { debug } = mk()
    await wait()
    debug.conditions.execChoice = 'project_default'
    debug.conditions.credentialSource = 'project'
    await wait()
    const exec = { execConfigMode: 'project_default' as const }
    expect(vi.mocked(previewEffectiveConfig).mock.calls.at(-1)![0]).toMatchObject({
      schemeId: 'rs-1', credentialSource: 'project', ...exec,
    })
    expect(vi.mocked(precheckRun).mock.calls.at(-1)![0][0]).toMatchObject({ credentialSource: 'project', ...exec })
    expect(debug.queryParams.value).toEqual({
      schemeId: 'rs-1', credentialSource: 'project', execConfigMode: 'project_default',
    })

    debug.conditions.execChoice = '3'                    // 显式选我的配置
    await wait()
    expect(debug.queryParams.value).toEqual({
      schemeId: 'rs-1', credentialSource: 'project', execConfigId: 3,
    })
    expect(vi.mocked(previewEffectiveConfig).mock.calls.at(-1)![0]).toMatchObject({ execConfigId: 3 })
  })

  it('条件变了重取;晚到的旧结论不盖掉新的', async () => {
    const { debug } = mk()
    await wait()
    let resolveOld!: (v: EffectiveConfigPreview) => void
    vi.mocked(previewEffectiveConfig).mockImplementationOnce(
      () => new Promise((r) => { resolveOld = r }))
    debug.conditions.execChoice = '3'
    await wait()
    debug.conditions.execChoice = '9'
    await wait()
    expect(previewEffectiveConfig).toHaveBeenCalledTimes(3)
    expect(debug.preview.value?.execConfigId).toBe(9)
    resolveOld({ ...PREVIEW, execConfigId: 3 })
    await Promise.resolve()
    expect(debug.preview.value?.execConfigId).toBe(9)      // 旧的那份没盖上来
  })

  it('有未保存的改动:stale,不追着重取;保存成功(戳变)后重取', async () => {
    const { state, debug } = mk()
    await wait()
    expect(debug.stale.value).toBe(false)
    state.dirty = true
    await nextTick()
    expect(debug.stale.value).toBe(true)
    expect(previewEffectiveConfig).toHaveBeenCalledTimes(1)
    state.stamp = 2                                     // 保存了(戳变)—— 但仍有未保存的?
    state.dirty = false
    await wait()
    expect(previewEffectiveConfig).toHaveBeenCalledTimes(2)
    expect(debug.stale.value).toBe(false)
  })

  it('读失败如实报错:预览被拒(409)时预检照常落地;预检失败单列,可重试', async () => {
    const { debug } = mk()
    vi.mocked(previewEffectiveConfig).mockRejectedValueOnce(
      new ApiError(409, 'participant_override_invalid', '调整不合法'))
    await wait()
    expect(debug.preview.value).toBeNull()
    expect(debug.previewError.value).toEqual({ code: 'participant_override_invalid', message: '调整不合法' })
    expect(debug.check.value).toEqual(PASS)
    vi.mocked(precheckRun).mockRejectedValueOnce(new ApiError(502, 'bad_gateway', '预检没完成'))
    await debug.refresh()
    await Promise.resolve(); await Promise.resolve()
    expect(debug.check.value).toBeNull()
    expect(debug.checkError.value?.code).toBe('bad_gateway')
    vi.mocked(precheckRun).mockResolvedValueOnce([PASS])
    await debug.refresh()
    await Promise.resolve(); await Promise.resolve()
    expect(debug.checkError.value).toBeNull()
    expect(debug.check.value).toEqual(PASS)
  })

  it('先读到、后被拒:旧预览不留着当结论(逐步回到「还不知道」)', async () => {
    const { debug } = mk()
    await wait()
    expect(debug.preview.value).not.toBeNull()
    vi.mocked(previewEffectiveConfig).mockRejectedValueOnce(
      new ApiError(404, 'exec_config_not_found', '配置已归档'))
    await debug.refresh()
    await wait()
    expect(debug.preview.value).toBeNull()
    expect(debug.previewError.value?.code).toBe('exec_config_not_found')
    expect(debug.stepStatus({ call: { service: SVC } } as never, 0, LABEL).tone).toBe('muted')
  })
})

describe('useComposerDebug · 调试期的临时调整', () => {
  const over = (identity: string) => ({ key: 'maker', service: SVC, identity })

  it('设置后进预览、预检、取数三处;同一格再设只留一条;恢复单条 / 全部', async () => {
    const { debug } = mk()
    await wait()
    debug.setOverride('maker', SVC, 'qa-temp')
    expect(debug.conditions.overrides).toEqual([over('qa-temp')])
    await wait()
    const withOver = { participantOverrides: [over('qa-temp')] }
    expect(vi.mocked(previewEffectiveConfig).mock.calls.at(-1)![0]).toMatchObject(withOver)
    expect(vi.mocked(precheckRun).mock.calls.at(-1)![0][0]).toMatchObject(withOver)
    expect(debug.queryParams.value).toMatchObject(withOver)

    debug.setOverride('maker', SVC, 'qa-temp2')
    expect(debug.conditions.overrides).toEqual([over('qa-temp2')])
    debug.restoreOverride('maker', SVC)
    expect(debug.conditions.overrides).toEqual([])
    debug.setOverride('maker', SVC, 'qa-temp')
    debug.restoreAllOverrides()
    expect(debug.conditions.overrides).toEqual([])
    expect(debug.overrideOf('maker', SVC)).toBeUndefined()
  })

  it('换了场景:调试期的调整清掉(只属于那一个场景的编辑期间)', async () => {
    const { state, debug } = mk()
    await wait()
    debug.setOverride('maker', SVC, 'qa-temp')
    state.sid = 'sc-2'
    await nextTick()
    expect(debug.conditions.overrides).toEqual([])
  })

  it('抽屉的「现状」读生效预览里那一格', async () => {
    const { debug } = mk()
    expect(debug.currentOf(LABEL)).toEqual({ identity: null, source: null })
    await wait()
    expect(debug.currentOf(LABEL)).toEqual({
      identity: 'qa-a', source: 'exec_config', originalIdentity: null,
    })
  })
})

describe('useComposerDebug · 摘要与结论条', () => {
  it('摘要:生效配置由谁定 · 环境名 · 池 · 系统数;环境名取不到降级为「环境 #id」', async () => {
    const { debug } = mk()
    await wait()
    expect(debug.summary.value).toEqual({
      config: '跟随项目默认 · SIT 标准', env: 'SIT', pool: '个人池', systems: 1,
    })
    debug.conditions.credentialSource = 'project'
    await wait()
    expect(debug.summary.value.pool).toBe('项目池')
    debug.envNames.value = {}
    expect(debug.summary.value.env).toBe('环境 #1')
  })

  it('预检通过:阻断 0、checkPassed;有缺口时出逐行文字、可就地补齐,计数跟着走', async () => {
    const { debug } = mk()
    await wait()
    expect(debug.blockingCount.value).toBe(0)
    expect(debug.checkPassed.value).toBe(true)
    expect(debug.checkLines.value).toEqual([])

    vi.mocked(precheckRun).mockResolvedValue([{ ...PASS, schemeValid: false,
      participantGaps: [{ key: 'maker', display: '制单人', service: SVC, label: LABEL }],
    }] as never)
    await debug.refresh()
    await Promise.resolve(); await Promise.resolve()
    expect(debug.blockingCount.value).toBe(1)
    expect(debug.checkPassed.value).toBe(false)
    expect(debug.checkLines.value[0]).toMatchObject({
      key: 'participants', action: 'fill-participants',
    })
    expect(debug.checkLines.value[0]!.text).toContain('制单人(maker)× b0-svc')
    // 画布的话:调试期间使用,不是运行弹窗的「仅本次使用」
    expect(debug.checkLines.value[0]!.text).toContain('调试期间使用')
    expect(debug.checkLines.value[0]!.text).not.toContain('仅本次使用')
  })

  it('上下文错误与配置错误各有专门的一行,也计入阻断', async () => {
    const { debug } = mk()
    vi.mocked(precheckRun).mockResolvedValue([{ ...PASS, schemeValid: false,
      contextError: { code: 'participant_override_invalid', message: '临时调整不合法', reason: 'target' },
    }] as never)
    await wait()
    expect(debug.contextErrorLine.value).toContain('换一个身份条目')
    expect(debug.blockingCount.value).toBe(1)

    vi.mocked(precheckRun).mockResolvedValue([{ ...PASS, schemeValid: false,
      execConfigError: { code: 'exec_config_not_found', message: '配置不可用' },
    }] as never)
    await debug.refresh()
    await Promise.resolve(); await Promise.resolve()
    expect(debug.execConfigErrorLine.value).toContain('执行配置')
    expect(debug.blockingCount.value).toBe(1)
  })

  it('场景没有运行方案:预览按零方案(不带 schemeId)、预检不发、摘要仍出', async () => {
    vi.mocked(listRunSchemes).mockResolvedValue([])
    const { debug } = mk()
    await wait()
    expect(debug.scheme.value).toBeNull()
    expect(vi.mocked(previewEffectiveConfig).mock.calls.at(-1)![0]).not.toHaveProperty('schemeId')
    expect(precheckRun).not.toHaveBeenCalled()
    expect(debug.queryParams.value).toEqual({ credentialSource: 'personal' })
    expect(debug.summary.value.systems).toBe(1)
    expect(debug.blockingCount.value).toBe(0)
  })

  it('逐步结论与取数旁小字走纯函数:预览到位后这一步的身份、账户与环境', async () => {
    const { debug } = mk()
    const step = { call: { service: SVC } } as never
    expect(debug.stepStatus(step, 0, LABEL).tone).toBe('muted')
    expect(debug.queryHint(debug.stepStatus(step, 0, LABEL))).toBeNull()
    await wait()
    const st = debug.stepStatus(step, 0, LABEL)
    expect(st.tone).toBe('ok')
    expect(debug.queryHint(st)?.text).toBe('SIT · maker01')
    expect(debug.isParticipantLabel(LABEL)).toBe(true)
    expect(debug.isParticipantLabel('qa-a')).toBe(false)
  })
})
