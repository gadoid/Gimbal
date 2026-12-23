/**
 * SchemeParticipantsSection — 方案工作台 · 参与者区(第三步第四片 P10,
 * 页面稿 P10「参与者与组合」的新模式;台账 §3.155)。
 * - 入参与发起同源:方案 id、方案自带的显式绑定(空 alias 不带)、方案版本
 *   成对;执行配置的两个键不带(方案固定 > 项目默认由后端按方案定)
 * - 场景没声明参与者 / 方案待修复 → 不发请求,只出说明
 * - 读失败报错 + 重试;版本冲突、方案已删 → 交给宿主(schemeConflict)
 * - 晚到的旧结论不盖掉新的
 */
import { describe, it, expect, vi, afterEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import * as runs from '@/api/runs'
import { ApiError } from '@/api/httpError'
import type { EffectiveConfigPreview, PreviewRequest } from '@/api/runs'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { ScenarioParticipant } from '@/types/plate'
import SchemeParticipantsSection from '../SchemeParticipantsSection.vue'

const preview = () => vi.spyOn(runs, 'previewEffectiveConfig')
const lastBody = () => vi.mocked(runs.previewEffectiveConfig).mock.calls.at(-1)?.[0] as PreviewRequest
const tid = (id: string) => `[data-testid="${id}"]`

const SCHEME: SchemeV2 = {
  schemeId: 'rs-002', schemeUid: 'uid-2', name: '冒烟', isDefault: false, revision: 4,
  repairStatus: 'ready', dataSetSelection: [], injectionEntryIds: [],
  serviceBindings: { 'svc-a': { alias: 'a-uat' }, 'svc-b': { alias: '' } },
  options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
}
const DECLS: ScenarioParticipant[] = [
  { key: 'auditor', display: '审核人', services: { 'svc-a': 'auditor' } },
]
const ROW = {
  key: 'auditor', display: '审核人', service: 'svc-a', label: 'auditor', identity: 'a-uat',
  steps: [1, 2], hooks: ['setup' as const], source: 'exec_config' as const,
  account: { id: 11, username: 'bob', envId: 3, isDefault: false },
}
const CFG: EffectiveConfigPreview = {
  env: null, services: {}, auths: {}, missingAuths: [], carry: {}, carryDefaults: {},
  execConfigId: 2, execConfigSource: 'project_default',
  participants: [ROW],
}

type Props = {
  scenarioId: string
  scheme: SchemeV2
  participantDecls: ScenarioParticipant[]
  execConfigNameOf: (id: number) => string
  projectId?: number | null
  stale?: boolean
  credentialSource?: 'personal' | 'project'
  resolveSource?: boolean
}

/** 挂载;凭证来源的 v-model 回环(受控口径:子发射、父回填才会重取) */
function mountSection(props: Partial<Props> = {}) {
  const w = mount(SchemeParticipantsSection, {
    props: {
      scenarioId: 'sc-1', scheme: SCHEME, participantDecls: DECLS,
      execConfigNameOf: (id: number) => `配置${id}`,
      'onUpdate:credentialSource': (v: 'personal' | 'project') => { void w.setProps({ credentialSource: v }) },
      ...props,
    },
    global: { plugins: [] },
  })
  return w
}

describe('SchemeParticipantsSection', () => {
  afterEach(() => { vi.restoreAllMocks() })

  // ── 入参与发起同源 ─────────────────────────────────────────────────
  it('按方案解析:入参 = 场景 + 方案 id + 方案自带的显式绑定 + 方案版本对;不带执行配置的两个键', async () => {
    preview().mockResolvedValue(CFG)
    const w = mountSection()
    await flushPromises()
    expect(runs.previewEffectiveConfig).toHaveBeenCalledTimes(1)
    expect(lastBody()).toEqual({
      scenarioId: 'sc-1', schemeId: 'rs-002',
      serviceBindings: { 'svc-a': { alias: 'a-uat' } },   // alias 空的不算显式
      expectedRevision: 4, expectedSchemeUid: 'uid-2',
    })
    expect(lastBody()).not.toHaveProperty('execConfigId')
    expect(lastBody()).not.toHaveProperty('execConfigMode')
    expect(lastBody()).not.toHaveProperty('credentialSource')   // 没有项目 = 个人池,不带键
    expect(w.find(tid('scheme-participant-table')).exists()).toBe(true)
    w.unmount()
  })

  it('明细行:参与者 · 键 / 服务 / 用于(步骤与前置)/ 身份条目 / 账户 / 来源', async () => {
    preview().mockResolvedValue(CFG)
    const w = mountSection()
    await flushPromises()
    const row = w.find(tid('scheme-participant-auditor'))
    expect(row.exists()).toBe(true)
    expect(row.text()).toContain('审核人 · auditor')
    expect(row.text()).toContain('svc-a')
    expect(row.text()).toContain('第 1、2 步、前置')
    expect(row.text()).toContain('a-uat')
    expect(row.text()).toContain('bob')
    expect(row.text()).toContain('执行配置')
    w.unmount()
  })

  it('没有步骤引用声明的参与者(回包空)→ 一行说明,不出表', async () => {
    preview().mockResolvedValue({ ...CFG, participants: [] })
    const w = mountSection()
    await flushPromises()
    expect(w.find(tid('scheme-participants-none')).exists()).toBe(true)
    expect(w.find(tid('scheme-participant-table')).exists()).toBe(false)
    w.unmount()
  })

  it('缺口:identity 为 null → 上方点名 + 行标「未匹配」', async () => {
    preview().mockResolvedValue({
      ...CFG,
      participants: [{ ...ROW, key: 'ops', label: 'ops', display: '运维', identity: null, account: null }],
    })
    const w = mountSection()
    await flushPromises()
    expect(w.find(tid('scheme-participant-gaps')).text()).toContain('1 个参与者还没有匹配身份条目')
    expect(w.find(tid('scheme-participant-gaps')).text()).toContain('运维')
    expect(w.find(tid('scheme-participant-ops')).text()).toContain('未匹配')
    w.unmount()
  })

  // ── 身份与映射来自哪一套 ───────────────────────────────────────────
  it('没固定 → 看预览回传的「这次生效的是哪一行」:跟随项目默认 · 名字', async () => {
    preview().mockResolvedValue(CFG)
    const w = mountSection()
    await flushPromises()
    expect(w.find(tid('scheme-exec-source')).text()).toContain('跟随项目默认 · 配置2')
    w.unmount()
  })

  it('固定了 → 一定是方案固定的那一套(不看预览回传)', async () => {
    preview().mockResolvedValue(CFG)   // 回传说 project_default / 2
    const w = mountSection({ scheme: { ...SCHEME, execConfigId: 9 } })
    await flushPromises()
    expect(w.find(tid('scheme-exec-source')).text()).toContain('方案固定 · 配置9')
    expect(w.find(tid('scheme-exec-source')).text()).not.toContain('跟随项目默认')
    w.unmount()
  })

  it('没固定、项目没有默认配置(回传 null)→ 标明未指定', async () => {
    preview().mockResolvedValue({ ...CFG, execConfigId: null, execConfigSource: null })
    const w = mountSection()
    await flushPromises()
    expect(w.find(tid('scheme-exec-source')).text()).toContain('未指定')
    w.unmount()
  })

  it('还没解析到 → 「解析中」,不先说一个可能错的', async () => {
    preview().mockResolvedValue(CFG)
    const w = mountSection()
    expect(w.find(tid('scheme-exec-source')).text()).toContain('解析中')
    expect(w.find(tid('scheme-exec-source')).text()).not.toContain('配置')
    await flushPromises()
    w.unmount()
  })

  // ── 凭证来源 ───────────────────────────────────────────────────────
  it('场景在项目里 → 出「凭证来源」;选项目凭证 → 带 credentialSource=project 重取', async () => {
    preview().mockResolvedValue(CFG)
    const w = mountSection({ projectId: 7 })
    await flushPromises()
    const sel = w.find(tid('scheme-credential-source'))
    expect(sel.exists()).toBe(true)
    expect(lastBody()).toMatchObject({ credentialSource: 'personal' })   // 在项目里恒带(缺省个人池)
    await sel.setValue('project')
    await flushPromises()
    expect(runs.previewEffectiveConfig).toHaveBeenCalledTimes(2)
    expect(lastBody()).toMatchObject({ credentialSource: 'project' })
    w.unmount()
  })

  it('没有项目 → 不出「凭证来源」(个人池,没有第二选)', async () => {
    preview().mockResolvedValue(CFG)
    const w = mountSection({ projectId: null })
    await flushPromises()
    expect(w.find(tid('scheme-credential-source')).exists()).toBe(false)
    w.unmount()
  })

  // ── 不解析的几种情形 ───────────────────────────────────────────────
  it('场景没声明参与者 → 不发请求,说明去哪里声明;来源那一行写「—」(不写「解析中」)', async () => {
    preview().mockResolvedValue(CFG)
    const w = mountSection({ participantDecls: [] })
    await flushPromises()
    expect(runs.previewEffectiveConfig).not.toHaveBeenCalled()
    expect(w.find(tid('scheme-participants-none-declared')).exists()).toBe(true)
    expect(w.find(tid('scheme-exec-source')).text()).not.toContain('解析中')
    expect(w.find(tid('scheme-exec-source')).text()).toContain('—')
    w.unmount()
  })

  it('resolveSource:没声明参与者也解析一次(宿主要来源的结论),说明照出「没有声明」', async () => {
    preview().mockResolvedValue({ ...CFG, participants: [] })
    const w = mountSection({ participantDecls: [], resolveSource: true })
    await flushPromises()
    expect(runs.previewEffectiveConfig).toHaveBeenCalledTimes(1)
    expect(w.find(tid('scheme-participants-none-declared')).exists()).toBe(true)
    expect(w.find(tid('scheme-participant-table')).exists()).toBe(false)
    expect(w.find(tid('scheme-exec-source')).text()).toContain('跟随项目默认 · 配置2')
    w.unmount()
  })

  it('resolveSource 下解析失败 → 报错并给重试(来源那一行不停在「解析中」)', async () => {
    preview()
      .mockRejectedValueOnce(new Error('网络异常'))
      .mockResolvedValueOnce({ ...CFG, participants: [] })
    const w = mountSection({ participantDecls: [], resolveSource: true })
    await flushPromises()
    expect(w.find(tid('scheme-participants-error')).text()).toContain('网络异常')
    expect(w.find(tid('scheme-exec-source')).text()).not.toContain('解析中')
    await w.find(tid('scheme-participants-retry')).trigger('click')
    await flushPromises()
    expect(w.find(tid('scheme-participants-error')).exists()).toBe(false)
    w.unmount()
  })

  it('resolveSource 迟到(项目能力晚于方案回来):起初不发请求;变真 → 解析一次;变回假 → 明细清掉、在途的作废、loading 复位', async () => {
    let release!: (v: EffectiveConfigPreview) => void
    preview()
      .mockReturnValueOnce(new Promise<EffectiveConfigPreview>((r) => { release = r }))
      .mockResolvedValue({ ...CFG, participants: [] })
    const w = mountSection({ participantDecls: [], resolveSource: false })
    await flushPromises()
    expect(runs.previewEffectiveConfig).not.toHaveBeenCalled()

    await w.setProps({ resolveSource: true })
    await flushPromises()
    expect(runs.previewEffectiveConfig).toHaveBeenCalledTimes(1)    // 迟到之后补上了
    expect(w.find(tid('scheme-exec-source')).text()).toContain('解析中')   // 这一次在途

    await w.setProps({ resolveSource: false })
    await flushPromises()
    release(CFG)                                                    // 在途的那一次回来
    await flushPromises()
    expect(w.find(tid('scheme-exec-source')).text()).not.toContain('解析中')   // loading 已复位
    expect(w.find(tid('scheme-exec-source')).text()).not.toContain('配置2')     // 结论没有落地
    expect(w.find(tid('scheme-participants-none-declared')).exists()).toBe(true)
    expect(w.emitted('schemeConflict')).toBeUndefined()

    await w.setProps({ resolveSource: true })                       // 再变真:重新解析
    await flushPromises()
    expect(runs.previewEffectiveConfig).toHaveBeenCalledTimes(2)
    expect(w.find(tid('scheme-exec-source')).text()).toContain('跟随项目默认 · 配置2')
    w.unmount()
  })

  it('source 事件:解析到带文字;换了方案先回空再回填(不拿上一个方案的结论)', async () => {
    preview().mockResolvedValue(CFG)
    const w = mountSection()
    // 挂载即给一次当前值(还没解析到 = 空串),不等第一次回包
    expect(w.emitted('source')).toHaveLength(1)
    expect(w.emitted('source')![0]![0]).toBe('')
    await flushPromises()
    expect(w.emitted('source')!.at(-1)![0]).toBe('跟随项目默认 · 配置2')
    const before = w.emitted('source')!.length
    await w.setProps({ scheme: { ...SCHEME, schemeId: 'rs-003', revision: 9 } })
    await flushPromises()
    // 换了方案:先回空(不拿上一个方案的结论),解析到再回填
    expect(w.emitted('source')!.slice(before).map((e) => e[0]))
      .toEqual(['', '跟随项目默认 · 配置2'])
    w.unmount()
  })

  it('方案待修复 → 不发请求(后端先过修复闸),说明修复后重新解析', async () => {
    preview().mockResolvedValue(CFG)
    const w = mountSection({ scheme: { ...SCHEME, repairStatus: 'blocked' } })
    await flushPromises()
    expect(runs.previewEffectiveConfig).not.toHaveBeenCalled()
    expect(w.find(tid('scheme-participants-blocked')).exists()).toBe(true)
    w.unmount()
  })

  // ── 失败 / 冲突 / 时序 ────────────────────────────────────────────
  it('读失败 → 报错(不是「没有参与者」);重试后再取', async () => {
    preview()
      .mockRejectedValueOnce(new Error('网络异常'))
      .mockResolvedValueOnce(CFG)
    const w = mountSection()
    await flushPromises()
    expect(w.find(tid('scheme-participants-error')).text()).toContain('网络异常')
    expect(w.find(tid('scheme-participants-none')).exists()).toBe(false)
    await w.find(tid('scheme-participants-retry')).trigger('click')
    await flushPromises()
    expect(runs.previewEffectiveConfig).toHaveBeenCalledTimes(2)
    expect(w.find(tid('scheme-participants-error')).exists()).toBe(false)
    expect(w.find(tid('scheme-participant-table')).exists()).toBe(true)
    w.unmount()
  })

  it('409 scheme_revision_conflict → 交给宿主(schemeConflict),明细空着', async () => {
    preview().mockRejectedValue(new ApiError(409, 'scheme_revision_conflict', '方案版本不一致'))
    const w = mountSection()
    await flushPromises()
    await flushPromises()
    expect(w.emitted('schemeConflict')).toHaveLength(1)
    expect(w.find(tid('scheme-participants-error')).exists()).toBe(true)
    w.unmount()
  })

  it('404 run_scheme_not_found(方案已被删)→ 同样交给宿主', async () => {
    preview().mockRejectedValue(new ApiError(404, 'run_scheme_not_found', 'run scheme x not found'))
    const w = mountSection()
    await flushPromises()
    await flushPromises()
    expect(w.emitted('schemeConflict')).toHaveLength(1)
    w.unmount()
  })

  it('其它错误 → 只报错,不惊动宿主', async () => {
    preview().mockRejectedValue(new ApiError(409, 'credential_source_invalid', '项目凭证池不可用'))
    const w = mountSection({ projectId: 7 })
    await flushPromises()
    await flushPromises()
    expect(w.emitted('schemeConflict')).toBeUndefined()
    expect(w.find(tid('scheme-participants-error')).text()).toContain('项目凭证池不可用')
    w.unmount()
  })

  it('晚到的旧结论不盖掉新的:换了方案修订重取,先发后到的那次丢弃', async () => {
    let resolveOld!: (v: EffectiveConfigPreview) => void
    preview()
      .mockReturnValueOnce(new Promise<EffectiveConfigPreview>((r) => { resolveOld = r }))
      .mockResolvedValueOnce({ ...CFG, execConfigId: 2, execConfigSource: 'project_default' })
    const w = mountSection()
    await flushPromises()
    await w.setProps({ scheme: { ...SCHEME, revision: 5 } })
    await flushPromises()
    expect(lastBody()).toMatchObject({ expectedRevision: 5 })
    expect(w.find(tid('scheme-exec-source')).text()).toContain('跟随项目默认 · 配置2')
    resolveOld({ ...CFG, execConfigId: 99, execConfigSource: 'personal' })
    await flushPromises()
    expect(w.find(tid('scheme-exec-source')).text()).not.toContain('配置99')
    w.unmount()
  })

  // ── 宿主给的状态 ───────────────────────────────────────────────────
  it('stale → 标「有未保存的修改,保存后更新」;结论照出', async () => {
    preview().mockResolvedValue(CFG)
    const w = mountSection({ stale: true })
    await flushPromises()
    expect(w.find(tid('scheme-participants-stale')).text()).toContain('有未保存的修改')
    expect(w.find(tid('scheme-participant-table')).exists()).toBe(true)
    w.unmount()
  })

  it('「去维护执行配置」→ 交给宿主定去处', async () => {
    preview().mockResolvedValue(CFG)
    const w = mountSection()
    await flushPromises()
    await w.find(tid('scheme-participants-manage')).trigger('click')
    expect(w.emitted('manage')).toHaveLength(1)
    w.unmount()
  })
})
