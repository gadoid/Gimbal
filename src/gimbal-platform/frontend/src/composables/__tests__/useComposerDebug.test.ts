/** useComposerDebug —— 编排页的调试条件(第三步第三片 · 画布;台账 §3.154):
 *  条件 → 生效预览 + 预检(只认已保存的那一份)→ 摘要 / 结论条 / 逐步结论;
 *  调试期的临时调整可恢复、换场景即清;取数、预览、预检带同一份条件 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { nextTick, reactive } from 'vue'
import { useComposerDebug } from '@/composables/useComposerDebug'
import { ApiError } from '@/api/http'
import { execContract } from '@/utils/exec-contract'
import type { EffectiveConfigPreview } from '@/api/runs'
import type { PrecheckResult, SchemeV2 } from '@/api/scenario-composer'

vi.mock('@/api/execConfigs', () => ({ listExecConfigs: vi.fn(), listProjectExecConfigs: vi.fn() }))
vi.mock('@/api/environments', () => ({ listEnvironments: vi.fn() }))
vi.mock('@/api/accountCombos', () => ({ listAccountCombos: vi.fn() }))
vi.mock('@/api/scenario-composer', () => ({ listRunSchemes: vi.fn(), precheckRun: vi.fn() }))
vi.mock('@/api/runs', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/runs')>()),
  previewEffectiveConfig: vi.fn(),
}))

import { listExecConfigs, listProjectExecConfigs } from '@/api/execConfigs'
import { listEnvironments } from '@/api/environments'
import { listAccountCombos } from '@/api/accountCombos'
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

function mk(init: { sid?: string | null; pid?: number | null; working?: string; configPid?: number | null } = {}) {
  const state = reactive({
    sid: 'sc-1' as string | null, pid: 7 as number | null, stamp: 1, dirty: false,
    participants: DECL,
    /** 项目工作选择(改造计划 S06):宿主从 stores/project 读;缺省跟随 */
    working: '' as string,
    /** 配置清单与组合按哪个项目取(改造计划 S07);缺省 = pid */
    configPid: undefined as number | null | undefined,
    ...init,
  })
  const debug = useComposerDebug({
    scenarioId: () => state.sid,
    projectId: () => state.pid,
    ...(init.configPid !== undefined ? { configProjectId: () => state.configPid ?? null } : {}),
    participants: () => state.participants,
    savedStamp: () => state.stamp,
    dirty: () => state.dirty,
    workingChoice: () => state.working,
  })
  return { state, debug }
}

beforeEach(() => {
  vi.mocked(listExecConfigs).mockReset().mockResolvedValue([
    { id: 3, name: '我的回归', isDefault: false, revision: 1, systems: [] }] as never)
  vi.mocked(listProjectExecConfigs).mockReset().mockResolvedValue([
    { id: 9, name: 'SIT 标准', isDefault: true, revision: 1, systems: [] }] as never)
  vi.mocked(listAccountCombos).mockReset().mockResolvedValue([])
  vi.mocked(listEnvironments).mockReset().mockResolvedValue([
    { id: 1, name: 'SIT', description: '', lines: {}, owner_id: null, is_default: false }])
  vi.mocked(listRunSchemes).mockReset().mockResolvedValue([scheme()])
  vi.mocked(previewEffectiveConfig).mockReset().mockResolvedValue(PREVIEW)
  vi.mocked(precheckRun).mockReset().mockResolvedValue([PASS])
})

describe('useComposerDebug · 前提与清单', () => {
  it('未保存(没有稳定 scenarioId):不取方案表、不发预览与预检 —— 后端无从解析;配置清单与组合照取(改造计划 S07:首存前就能按当前配置选人)', async () => {
    const { debug } = mk({ sid: null })
    await wait()
    expect(debug.ready.value).toBe(false)
    expect(listRunSchemes).not.toHaveBeenCalled()
    expect(listExecConfigs).toHaveBeenCalledTimes(1)
    expect(listProjectExecConfigs).toHaveBeenCalledWith(7)
    expect(listAccountCombos).toHaveBeenCalledWith(7, 'participant')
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

describe('useComposerDebug · 条件变了,旧结论立刻作废(评审整改;台账 §3.156)', () => {
  const step = { call: { service: SVC } } as never
  const deferred = <T,>(): { promise: Promise<T>; resolve: (v: T) => void } => {
    let resolve!: (v: T) => void
    const promise = new Promise<T>((r) => { resolve = r })
    return { promise, resolve }
  }
  const settle = async () => { await Promise.resolve(); await Promise.resolve() }

  it('条件一变(不等防抖):手里的预览与预检清掉、loading 置起;新结论回来之前不再有「检查通过」', async () => {
    const { debug } = mk()
    await wait()
    expect(debug.checkPassed.value).toBe(true)
    expect(debug.queryHint(debug.stepStatus(step, 0, LABEL))?.text).toBe('SIT · maker01')
    const nextPreview = deferred<EffectiveConfigPreview>()
    const nextCheck = deferred<PrecheckResult[]>()
    vi.mocked(previewEffectiveConfig).mockReturnValueOnce(nextPreview.promise)
    vi.mocked(precheckRun).mockReturnValueOnce(nextCheck.promise)

    debug.conditions.credentialSource = 'project'
    await nextTick()                                              // 监听已跑;防抖还没到
    expect(previewEffectiveConfig).toHaveBeenCalledTimes(1)         // 新请求还没发
    expect(debug.preview.value).toBeNull()                         // 旧结论已经撤下
    expect(debug.check.value).toBeNull()
    expect(debug.loading.value).toBe(true)
    expect(debug.checkPassed.value).toBe(false)
    expect(debug.stepStatus(step, 0, LABEL).tone).toBe('muted')    // 逐步回到「还不知道」
    expect(debug.queryHint(debug.stepStatus(step, 0, LABEL))).toBeNull()
    expect(debug.queryParams.value).toMatchObject({ credentialSource: 'project' })   // 取数此刻已按新条件

    await wait()                                                  // 防抖到了:新请求在途
    expect(previewEffectiveConfig).toHaveBeenCalledTimes(2)
    expect(debug.preview.value).toBeNull()                        // 在途:旧的也没有回来
    expect(debug.check.value).toBeNull()
    expect(debug.checkPassed.value).toBe(false)

    const row = PREVIEW.participants![0]!
    nextPreview.resolve({
      ...PREVIEW,
      participants: [{ ...row, account: { id: 12, username: 'proj01', envId: 1, isDefault: false } }],
    })
    nextCheck.resolve([PASS] as never)
    await settle()
    expect(debug.checkPassed.value).toBe(true)
    expect(debug.queryHint(debug.stepStatus(step, 0, LABEL))?.text).toBe('SIT · proj01')
  })

  it('上一轮还在途时改条件:它回来也不落地(不等它撞上新条件)', async () => {
    const oldPreview = deferred<EffectiveConfigPreview>()
    const oldCheck = deferred<PrecheckResult[]>()
    vi.mocked(previewEffectiveConfig).mockReturnValueOnce(oldPreview.promise)
    vi.mocked(precheckRun).mockReturnValueOnce(oldCheck.promise)
    const { debug } = mk()
    await wait()                                                  // 第一轮已发、在途
    debug.conditions.execChoice = '3'
    await nextTick()
    oldPreview.resolve(PREVIEW)
    oldCheck.resolve([PASS] as never)
    await settle()
    expect(debug.preview.value).toBeNull()
    expect(debug.check.value).toBeNull()
    expect(debug.loading.value).toBe(true)                        // 等的是新那一轮
  })

  it('换了场景:上一个场景的结论立刻清掉(别的场景的账户不能留在屏上)', async () => {
    const { state, debug } = mk()
    await wait()
    expect(debug.preview.value).not.toBeNull()
    state.sid = 'sc-2'
    await nextTick()
    expect(debug.preview.value).toBeNull()
    expect(debug.check.value).toBeNull()
    expect(debug.loading.value).toBe(true)
    await wait()
    expect(vi.mocked(previewEffectiveConfig).mock.calls.at(-1)![0].scenarioId).toBe('sc-2')
  })

  it('保存成功(戳变):重取期间不显示旧结论', async () => {
    const { state, debug } = mk()
    await wait()
    expect(debug.preview.value).not.toBeNull()
    state.stamp = 2
    await nextTick()
    expect(debug.preview.value).toBeNull()
    expect(debug.check.value).toBeNull()
    expect(debug.loading.value).toBe(true)
  })

  it('直接调 refresh(重试 / 宿主):新一轮开始时旧结论先清掉,不与新请求同屏', async () => {
    const { debug } = mk()
    await wait()
    expect(debug.preview.value).not.toBeNull()
    const next = deferred<EffectiveConfigPreview>()
    vi.mocked(previewEffectiveConfig).mockReturnValueOnce(next.promise)
    void debug.refresh()                                          // 不等它
    expect(debug.preview.value).toBeNull()
    expect(debug.check.value).toBeNull()
    expect(debug.loading.value).toBe(true)
    next.resolve(PREVIEW)
    await settle()
    expect(debug.preview.value).not.toBeNull()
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
    // 改造计划 S09:连带这一格实际取到的账户(抽屉的差异块按它说账户 / 环境变没变)
    expect(debug.currentOf(LABEL)).toEqual({
      identity: 'qa-a', source: 'exec_config', originalIdentity: null,
      account: { username: 'maker01', envId: 1 },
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

describe('useComposerDebug · 另存为执行配置的底与计划(2026-12-25 小件)', () => {
  it('底 = 解析出来的那一套(生效预览的 execConfigId 最可靠):显式选了别的也认解析值,名字从清单里带出来', async () => {
    const { debug } = mk()
    await wait()
    // 解析出来的是项目默认行:标 projectScope(改造计划 S09 —— 与运行弹窗同一份
    // utils/participant-adjust;此前画布这一边不标,弹窗要先去个人入口撞一次 404)
    expect(debug.saveAsBase.value).toEqual({ id: 9, name: 'SIT 标准', projectScope: true })
    // 显式选 #3(我的回归)但解析出来的是 #9:底认解析值 —— 显式与预览不一致的
    // 小窗口里,预览已按新条件作废清空(invalidate),不会走到这一步;这里钉的是优先级
    debug.conditions.execChoice = '3'
    expect(debug.saveAsBase.value).toEqual({ id: 9, name: 'SIT 标准', projectScope: true })
  })

  it('预览没解析出配置时按选择链推:显式选的 > 方案固定 > 项目默认;都没有 = null(抽屉不出另存键)', async () => {
    vi.mocked(previewEffectiveConfig).mockResolvedValue({ ...PREVIEW, execConfigId: undefined } as never)
    // 方案固定了 #3:显式选的优先于固定,跟随时用固定的
    vi.mocked(listRunSchemes).mockResolvedValue([scheme({ execConfigId: 3 })])
    const { debug } = mk()
    await wait()
    debug.conditions.execChoice = '3'   // 显式选「我的回归」(个人配置 #3)
    expect(debug.saveAsBase.value).toEqual({ id: 3, name: '我的回归', projectScope: false })
    debug.conditions.execChoice = ''    // 跟随 → 方案固定的 #3
    expect(debug.saveAsBase.value).toEqual({ id: 3, name: '我的回归', projectScope: false })
    // 都没有(单独一个 composable:方案没固定、项目没有默认、也没显式选)→ null
    vi.mocked(listProjectExecConfigs).mockResolvedValue([])
    vi.mocked(listRunSchemes).mockResolvedValue([scheme()])
    const { debug: d2 } = mk()
    await wait()
    expect(d2.saveAsBase.value).toBeNull()
  })

  it('方案被删(404 run_scheme_not_found):重取一次方案表;再失败不重取(第三十一轮评审整改)', async () => {
    const { debug } = mk()
    await wait()
    const callsBefore = vi.mocked(listRunSchemes).mock.calls.length
    const gone = new ApiError(404, 'run_scheme_not_found', '方案已不存在')
    vi.mocked(previewEffectiveConfig).mockRejectedValue(gone)
    vi.mocked(precheckRun).mockRejectedValue(gone)
    void debug.refresh()
    await wait()
    // 预览与预检都撞到 404:方案表只重取一次
    expect(vi.mocked(listRunSchemes).mock.calls.length).toBe(callsBefore + 1)
    void debug.refresh()
    await wait()
    expect(vi.mocked(listRunSchemes).mock.calls.length).toBe(callsBefore + 1)
  })

  it('saveAsPlan:抽屉这一格并进调整清单(其余照旧),底一并交给配套弹窗', async () => {
    const { debug } = mk()
    debug.setOverride('auditor', SVC, 'qa-aud')
    await wait()
    const plan = debug.saveAsPlan({ key: 'maker', service: SVC, identity: 'qa-new' })
    expect(plan).toEqual({
      baseId: 9, baseName: 'SIT 标准',
      overrides: [
        { key: 'auditor', service: SVC, identity: 'qa-aud' },
        { key: 'maker', service: SVC, identity: 'qa-new' },
      ],
      // 场景所属项目一并交给弹窗:底可能是项目行,要走项目入口读(第三十一轮评审整改)
      projectId: 7,
      // 底是项目默认行:标出来,弹窗直接走项目入口(改造计划 S09;此前这里不标)
      baseScope: 'project',
    })
    // 底算不出时给 null,宿主不开弹窗
    vi.mocked(previewEffectiveConfig).mockResolvedValue({ ...PREVIEW, execConfigId: undefined } as never)
    vi.mocked(listProjectExecConfigs).mockResolvedValue([])
    const { state, debug: d2 } = mk()
    state.stamp += 0
    await wait()
    expect(d2.saveAsPlan({ key: 'maker', service: SVC, identity: 'qa-new' })).toBeNull()
  })
})

describe('useComposerDebug — 执行配置的初值 = 项目工作选择(改造计划 S06;台账 §3.197)', () => {
  // 工作选择在 stores/project(按用户 + 项目记在本标签页,只存引用)。调试条里的选择器
  // 以它为初值:只读,不写回 —— 在这里改选是本次编辑期间的临时改选,「恢复」回到
  // 工作选择。换了场景 / 项目 → 改选作废、重新取;工作选择晚到 / 在别处变了而这里
  // 没改过 → 跟着走。三个请求面(取数 / 预览 / 预检)带的都是同一个值。
  it('没给工作选择 = 恒跟随(既有行为不变)', () => {
    const { debug } = mk()
    expect(debug.workingChoice.value).toBe('')
    expect(debug.conditions.execChoice).toBe('')
    expect(debug.execOverridden.value).toBe(false)
  })

  it('初值取工作选择:取数参数 / 生效预览 / 预检入参都带那一套;没改选时工作选择变了跟着走', async () => {
    const { state, debug } = mk({ working: '3' })
    expect(debug.conditions.execChoice).toBe('3')
    expect(debug.queryParams.value.execConfigId).toBe(3)
    expect(debug.previewBody.value?.execConfigId).toBe(3)
    state.working = '4'
    await nextTick()
    expect(debug.conditions.execChoice).toBe('4')
    expect(debug.queryParams.value.execConfigId).toBe(4)
    expect(debug.execOverridden.value).toBe(false)
  })

  it('改选后:工作选择变了不跟着走;「恢复」回到工作选择', async () => {
    const { state, debug } = mk({ working: '3' })
    debug.setExecChoice('4')
    expect(debug.conditions.execChoice).toBe('4')
    expect(debug.execOverridden.value).toBe(true)
    state.working = '9'
    await nextTick()
    expect(debug.conditions.execChoice, '改过的不动').toBe('4')
    expect(debug.workingChoice.value).toBe('9')
    debug.restoreExecChoice()
    expect(debug.conditions.execChoice).toBe('9')
    expect(debug.execOverridden.value).toBe(false)
  })

  it('改选成与工作选择相同的值不算改选;选回跟随也算改选(工作选择非空时)', async () => {
    const { state, debug } = mk({ working: '3' })
    debug.setExecChoice('3')
    expect(debug.execOverridden.value).toBe(false)
    debug.setExecChoice('')
    expect(debug.execOverridden.value, '显式选了跟随 ≠ 工作选择(3)').toBe(true)
    state.working = ''
    await nextTick()
    expect(debug.execOverridden.value, '工作选择自己也回到跟随了:不再算改选').toBe(false)
  })

  it('换了场景所属的项目:改选作废、改按新项目的工作选择(不携带上个项目的临时条件)', async () => {
    const { state, debug } = mk({ working: '3' })
    debug.setExecChoice('4')
    state.pid = 8
    state.working = '7'
    await nextTick()
    expect(debug.conditions.execChoice).toBe('7')
    expect(debug.execOverridden.value).toBe(false)
  })

  it('换了场景:改选与调试调整一并作废,重新取工作选择', async () => {
    const { state, debug } = mk({ working: '3' })
    debug.setExecChoice('4')
    debug.setOverride('maker', SVC, 'qa-temp')
    expect(debug.conditions.overrides).toHaveLength(1)
    state.sid = 'sc-2'
    await nextTick()
    expect(debug.conditions.execChoice).toBe('3')
    expect(debug.execOverridden.value).toBe(false)
    expect(debug.conditions.overrides).toHaveLength(0)
  })

  it('工作选择晚到(授权前读不到 = 跟随):没改过就跟着走;改过了不动', async () => {
    const { state, debug } = mk()
    expect(debug.conditions.execChoice).toBe('')
    state.working = '3'
    await nextTick()
    expect(debug.conditions.execChoice).toBe('3')
    debug.setExecChoice('4')
    state.working = '5'
    await nextTick()
    expect(debug.conditions.execChoice).toBe('4')
  })

  it('预检入参随初值:工作选择那一套下到预检条目', async () => {
    vi.mocked(listRunSchemes).mockResolvedValue([scheme()])
    vi.mocked(previewEffectiveConfig).mockResolvedValue(PREVIEW as never)
    vi.mocked(precheckRun).mockResolvedValue([PASS] as never)
    mk({ working: '3' })
    await wait()
    const item = vi.mocked(precheckRun).mock.calls.at(-1)?.[0][0]
    expect(item?.execConfigId).toBe(3)
    expect(item?.execConfigContract, '新版契约的开关仍关着').toBeUndefined()
  })
})

describe('从当前配置提取候选(改造计划 S07;台账 §3.198)', () => {
  const CFG = {
    id: 9, name: 'SIT 标准', isDefault: true, revision: 1, systems: [
      { service: SVC, bindings: {}, carryOverrides: {}, participants: { maker: 'qa-a', keeper: 'qa-k' } },
      { service: 'b0-ref', bindings: {}, carryOverrides: {}, mode: 'reference' as const, comboRef: 2, overrides: {} },
    ],
  }
  const COMBO = {
    id: 2, projectId: 7, name: '组合 2', description: '', isDefault: false, revision: 1,
    referenceCount: 0, kind: 'participant' as const, system: 'fin',
    entries: [{ service: 'b0-ref', participants: { clerk: 'qa-c' } }],
  }

  beforeEach(() => {
    vi.mocked(listProjectExecConfigs).mockResolvedValue([CFG] as never)
    vi.mocked(listAccountCombos).mockResolvedValue([COMBO] as never)
  })

  it('currentConfig:跟随 = 项目默认行;工作选择 / 临时改选变了跟着变;不在清单里 = null', async () => {
    const { state, debug } = mk()
    await wait()
    expect(debug.currentConfig.value?.id).toBe(9)
    state.working = '3'
    await nextTick()
    expect(debug.currentConfig.value?.id).toBe(3)
    debug.setExecChoice('77')
    await nextTick()
    expect(debug.currentConfig.value).toBeNull()
    debug.setExecChoice('')
    await nextTick()
    expect(debug.currentConfig.value?.id).toBe(9)
  })

  it('跟随时方案固定了配置:当前配置是固定的那一行(与后端解析同一优先级);显式选了听显式的', async () => {
    vi.mocked(listRunSchemes).mockResolvedValue([scheme({ execConfigId: 3 })])
    const { debug } = mk()
    await wait()
    expect(debug.currentConfig.value?.id).toBe(3)
    debug.setExecChoice('9')
    await nextTick()
    expect(debug.currentConfig.value?.id).toBe(9)
  })

  it('candidatesFor(服务):当前配置在那个服务上的候选;场景已在这个服务上声明的键不列(同一键只显示一次)', async () => {
    const { debug } = mk()
    await wait()
    expect(debug.candidatesFor(SVC).candidates.map((c) => c.key)).toEqual(['keeper'])
    expect(debug.candidatesFor('b0-ref').candidates).toEqual([
      { key: 'clerk', identity: 'qa-c', source: 'inherited', declaredElsewhere: false, keyOk: true },
    ])
    expect(debug.candidatesFor('no-such').candidates).toEqual([])
  })

  it('引用的组合读不到:那一条标 unavailable(候选列不出来,如实说);直接条目照列', async () => {
    vi.mocked(listAccountCombos).mockResolvedValue([])
    const { debug } = mk()
    await wait()
    expect(debug.candidatesFor('b0-ref')).toEqual({ candidates: [], unavailable: true })
    expect(debug.candidatesFor(SVC).unavailable).toBe(false)
  })

  it('未保存的场景:同样有当前配置与候选(首存前就能选人);没有项目 = 不取项目配置与组合、没有候选', async () => {
    vi.mocked(listAccountCombos).mockResolvedValue([COMBO] as never)
    const { debug } = mk({ sid: null })
    await wait()
    expect(debug.ready.value).toBe(false)
    expect(debug.currentConfig.value?.id).toBe(9)
    expect(debug.candidatesFor('b0-ref').candidates.map((c) => c.key)).toEqual(['clerk'])
    vi.mocked(listProjectExecConfigs).mockClear()
    vi.mocked(listAccountCombos).mockClear()
    const none = mk({ sid: null, pid: null })
    await wait()
    expect(listProjectExecConfigs).not.toHaveBeenCalled()
    expect(listAccountCombos).not.toHaveBeenCalled()
    expect(none.debug.currentConfig.value).toBeNull()
    expect(none.debug.candidatesFor(SVC).candidates).toEqual([])
  })

  it('localMappingOf(键, 服务):草稿未保存时的本地结论 —— 当前配置在这一格里指向的条目;没有这一格 / 没有当前配置如实说(不伪报账户与登录)', async () => {
    const { debug } = mk({ sid: null })
    await wait()
    expect(debug.ready.value).toBe(false)
    expect(debug.localMappingOf('maker', SVC)).toEqual({ kind: 'mapped', identity: 'qa-a', configName: 'SIT 标准' })
    expect(debug.localMappingOf('keeper', SVC)).toEqual({ kind: 'mapped', identity: 'qa-k', configName: 'SIT 标准' })
    expect(debug.localMappingOf('clerk', SVC)).toEqual({ kind: 'unmapped', configName: 'SIT 标准' })
    expect(debug.localMappingOf('maker', 'no-such')).toEqual({ kind: 'unmapped', configName: 'SIT 标准' })
    expect(debug.localMappingOf('clerk', 'b0-ref')).toEqual({ kind: 'mapped', identity: 'qa-c', configName: 'SIT 标准' })
    // 引用的组合读不到:这一格本地下不了结论(保存后复核),不冒充「未映射」
    vi.mocked(listAccountCombos).mockResolvedValue([])
    const none = mk({ sid: null })
    await wait()
    expect(none.debug.localMappingOf('maker', 'b0-ref')).toEqual({ kind: 'unknown', configName: 'SIT 标准' })
    expect(none.debug.localMappingOf('maker', 'no-such')).toEqual({ kind: 'unmapped', configName: 'SIT 标准' })
    // 没有当前配置(没有项目、也没显式选)
    const noCfg = mk({ sid: null, pid: null })
    await wait()
    expect(noCfg.debug.localMappingOf('maker', SVC)).toEqual({ kind: 'no-config', configName: undefined })
  })

  it('configProjectId:配置清单与组合按它取(场景所属项目,任何种类);不给 = 按 projectId', async () => {
    vi.mocked(listProjectExecConfigs).mockClear()
    vi.mocked(listAccountCombos).mockClear()
    mk({ configPid: 8 })
    await wait()
    expect(listProjectExecConfigs).toHaveBeenCalledWith(8)
    expect(listAccountCombos).toHaveBeenCalledWith(8, 'participant')
    expect(listProjectExecConfigs).not.toHaveBeenCalledWith(7)
  })
})

describe('useComposerDebug · 新版交互契约(改造计划 S08;台账 §3.199)', () => {
  /** 取数 / 预览 / 预检三处的入参里与契约有关的键 */
  const shapes = (debug: ReturnType<typeof useComposerDebug>) => ({
    query: debug.queryParams.value as Record<string, unknown>,
    preview: debug.previewBody.value as Record<string, unknown> | null,
    precheck: vi.mocked(precheckRun).mock.calls.at(-1)?.[0][0] as Record<string, unknown> | undefined,
  })
  const CONTRACT_KEYS = ['execConfigContract', 'expectedScenarioRevision', 'inputCredential']

  it('开关缺省关:取数 / 预览 / 预检三处都不带标记与证据(与此前逐字节同形)', async () => {
    const { debug } = mk()
    await wait()
    for (const [where, body] of Object.entries(shapes(debug))) {
      for (const k of CONTRACT_KEYS) expect(body, `${where}.${k}`).not.toHaveProperty(k)
    }
  })

  it('开关开:三处都带 execConfigContract = v2 —— 跟随与显式两种值都带;取数只读不带证据', async () => {
    execContract.enabled = true
    try {
      const { state, debug } = mk()
      await wait()
      for (const [where, body] of Object.entries(shapes(debug))) {
        expect(body, where).toHaveProperty('execConfigContract', 'v2')
      }
      expect(shapes(debug).query).not.toHaveProperty('inputCredential')
      state.working = '3'
      await nextTick()
      await wait()
      for (const [where, body] of Object.entries(shapes(debug))) {
        expect(body, where).toHaveProperty('execConfigContract', 'v2')
      }
      expect(shapes(debug).query).toMatchObject({ execConfigId: 3 })
    } finally {
      execContract.enabled = false
    }
  })

  it('角色切换 A→B→A:第一次 A 的晚到结论不落地,手里是最后一次 A 的结论', async () => {
    // 第一次 A(跟随)的预览悬着;切到 B(显式 3)再切回 A —— 两次切换各自作废在途的那一轮
    let releaseA!: (v: unknown) => void
    vi.mocked(previewEffectiveConfig).mockReturnValueOnce(new Promise((r) => { releaseA = r }) as never)
    const { state, debug } = mk()
    await wait()
    expect(previewEffectiveConfig).toHaveBeenCalledTimes(1)
    state.working = '3'
    await nextTick()
    await wait()
    state.working = ''
    await nextTick()
    await wait()
    expect(previewEffectiveConfig).toHaveBeenCalledTimes(3)
    const last = vi.mocked(previewEffectiveConfig).mock.calls.at(-1)![0]
    expect(last).not.toHaveProperty('execConfigId')
    // 第一次 A 的回包此时才到:不盖掉最后一次 A 的结论(序号已经不对)
    releaseA({ ...PREVIEW, env: { environmentId: 99, environmentSource: 'identity' } })
    await wait()
    expect(debug.preview.value?.env?.environmentId).toBe(1)
    expect(debug.preview.value).not.toBeNull()
    void releaseA
  })
})
