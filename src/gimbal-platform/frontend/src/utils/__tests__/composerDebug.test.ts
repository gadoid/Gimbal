/** composerDebug.ts —— 调试条件下的逐步结论(纯函数;第三步第三片 · 画布,台账 §3.154):
 *  读生效预览,身份 → 账户 → 环境 → 地址逐项;缺口是缺口、还不知道是还不知道,
 *  不把后者画成前者 */
import { describe, it, expect } from 'vitest'
import type { EffectiveConfigPreview, PreviewParticipant } from '@/api/runs'
import type { ScenarioParticipant, StepView } from '@/types/plate'
import { debugConditionsKey, queryHintOf, stepDebugStatus } from '@/utils/composerDebug'

const SVC = 'b0-svc'
const LABEL = 'p-maker-b0-svc'
const MAKER: ScenarioParticipant = { key: 'maker', display: '制单人', services: { [SVC]: LABEL } }
const ENV = { 1: 'SIT' }

function preview(over: Partial<EffectiveConfigPreview> = {}): EffectiveConfigPreview {
  return {
    env: { environmentId: 1, environmentSource: 'identity' },
    services: { [SVC]: { url: 'http://b0-deploy', source: 'alias' } },
    auths: {}, missingAuths: [], carry: {}, carryDefaults: {}, ...over,
  }
}
const partRow = (over: Record<string, unknown> = {}) => ({
  key: 'maker', display: '制单人', service: SVC, label: LABEL, steps: [1], hooks: [],
  ...over,
} as unknown as PreviewParticipant)
const account = { id: 11, username: 'maker01', envId: 1, isDefault: false }
const step = { call: { service: SVC } } as unknown as StepView
const input = (identity: string | null) => ({ step, stepIndex: 0, identity, participants: [MAKER], envNames: ENV })

describe('stepDebugStatus(逐步结论读生效预览)', () => {
  it('没有生效预览 = 还不知道:一条说明,不出缺口;执行人是参与者时抽屉的目标照给', () => {
    const st = stepDebugStatus(input(LABEL), null)
    expect(st.tone).toBe('muted')
    expect(st.items).toHaveLength(1)
    expect(st.items[0]!.text).toContain('场景保存后')
    expect(st.identity).toBeNull()
    expect(st.target).toEqual({ key: 'maker', service: SVC, label: LABEL, display: '制单人' })
  })

  it('执行人是参与者、映射到了条目并取到账户:身份 / 账户 / 环境 / 地址四项都过', () => {
    const st = stepDebugStatus(input(LABEL), preview({
      participants: [partRow({ identity: 'qa-maker', source: 'exec_config', account })],
    }))
    expect(st.tone).toBe('ok')
    expect(st.identity).toBe('qa-maker')
    expect(st.source).toBe('exec_config')
    expect(st.account).toEqual({ username: 'maker01', envId: 1 })
    expect(st.items.map((i) => i.tone)).toEqual(['ok', 'ok', 'ok', 'ok'])
    expect(st.items[0]!.text).toBe('身份条目 qa-maker')
    expect(st.items[1]!.text).toBe('账户 maker01 · SIT')
    expect(st.items[2]!.text).toBe('环境 SIT(身份标签)')
    expect(st.items[3]!.text).toBe('地址 http://b0-deploy')
  })

  it('参与者缺口(执行配置里没有映射):「未匹配」是缺项,不是「取用到谁」', () => {
    const st = stepDebugStatus(input(LABEL), preview({
      participants: [partRow({ identity: null, source: null, account: null })],
    }))
    expect(st.tone).toBe('gap')
    expect(st.identity).toBeNull()
    expect(st.items[0]!.text).toBe('制单人(maker)× b0-svc 未匹配身份条目 —— 所选执行配置里没有它的映射')
  })

  it('映射到了条目、但所选凭证池里取不到账户:身份算数,账户是缺项', () => {
    const st = stepDebugStatus(input(LABEL), preview({
      participants: [partRow({ identity: 'qa-maker', source: 'exec_config', account: null })],
    }))
    expect(st.tone).toBe('gap')
    expect(st.identity).toBe('qa-maker')
    expect(st.account).toBeNull()
    expect(st.items[1]!.text).toContain('取不到账户')
  })

  it('调试期临时指定的那一格:来源是 request_override,话里带原条目 / 原为缺口', () => {
    const st = stepDebugStatus(input(LABEL), preview({
      participants: [partRow({ identity: 'qa-temp', source: 'request_override', originalIdentity: 'qa-maker', account })],
    }))
    expect(st.source).toBe('request_override')
    expect(st.items[0]!.text).toContain('调试期临时指定,原 qa-maker')
    const gap = stepDebugStatus(input(LABEL), preview({
      participants: [partRow({ identity: 'qa-temp', source: 'request_override', originalIdentity: null, account })],
    }))
    expect(gap.items[0]!.text).toContain('调试期临时指定,原为缺口')
  })

  it('生效预览里还没有这一格(场景刚改、没保存):还不知道,不报缺口', () => {
    const st = stepDebugStatus(input(LABEL), preview({ participants: [] }))
    expect(st.tone).toBe('muted')
    expect(st.items[0]!.text).toContain('生效预览里还没有「制单人」这一格')
    expect(st.identity).toBeNull()
  })

  it('步骤直引的条目:预览的条目装载行给出账户(没带账号时按账户 id 点名)', () => {
    const st = stepDebugStatus(input('qa-direct'), preview({
      auths: { 'qa-direct': { bindingId: 5, system: SVC, envId: 1, isDefault: false } },
    }))
    expect(st.tone).toBe('ok')
    expect(st.source).toBe('direct')
    expect(st.account).toEqual({ username: '账户 #5', envId: 1 })
    expect(st.target).toBeNull()
  })

  it('直引的条目在所选池里取不到账户:缺项;预览里没有这一行:还不知道', () => {
    const missing = stepDebugStatus(input('qa-direct'), preview({ missingAuths: ['qa-direct'] }))
    expect(missing.tone).toBe('gap')
    expect(missing.identity).toBe('qa-direct')
    const absent = stepDebugStatus(input('qa-direct'), preview())
    expect(absent.tone).toBe('muted')
    expect(absent.identity).toBeNull()
  })

  it('这一步没点名身份(取数按服务回退):身份一项只说明,不算缺项也不算过', () => {
    const st = stepDebugStatus(input(null), preview())
    expect(st.tone).toBe('muted')
    expect(st.identity).toBeNull()
    expect(st.items[0]!.text).toContain('没有点名身份')
  })

  it('环境定不下来是「不对」(得去别处改),压过其余各项的色调', () => {
    const st = stepDebugStatus(input(LABEL), preview({
      env: null,
      participants: [partRow({ identity: 'qa-maker', source: 'exec_config', account })],
    }))
    expect(st.tone).toBe('bad')
    expect(st.items.map((i) => i.tone)).toEqual(['ok', 'ok', 'bad', 'ok'])
    expect(st.items[2]!.text).toContain('环境定不下来')
    expect(st.items[3]!.text).toBe('地址 http://b0-deploy')
  })

  it('地址未落点是「不对」(得去别处改),压过其余各项的色调', () => {
    const st = stepDebugStatus(input(LABEL), preview({
      services: {},
      participants: [partRow({ identity: 'qa-maker', source: 'exec_config', account })],
    }))
    expect(st.tone).toBe('bad')
    expect(st.items.map((i) => i.tone)).toEqual(['ok', 'ok', 'ok', 'bad'])
    expect(st.items[2]!.text).toBe('环境 SIT(身份标签)')
    expect(st.items[3]!.text).toBe(`服务 ${SVC} 的地址未落点`)
  })

  it('环境名取不到时降级为「环境 #id」;步骤没选服务时地址那一项点名「未选」', () => {
    const st = stepDebugStatus({ ...input(LABEL), envNames: {} }, preview({
      participants: [partRow({ identity: 'qa-maker', source: 'exec_config', account })],
    }))
    expect(st.items[1]!.text).toBe('账户 maker01 · 环境 #1')
    expect(st.items[2]!.text).toBe('环境 #1(身份标签)')
    const noSvc = stepDebugStatus(
      { step: { call: { service: '' } } as unknown as StepView, stepIndex: 0, identity: null,
        participants: [MAKER], envNames: ENV }, preview())
    expect(noSvc.items.at(-1)!.text).toContain('(未选)')
    expect(noSvc.target).toBeNull()
  })
})

describe('queryHintOf(取数旁的小字)', () => {
  it('点不出将用谁(缺口 / 还不知道)时不出字;取得到写「环境 · 账户」,悬停说清来源', () => {
    expect(queryHintOf(stepDebugStatus(input(LABEL), null), ENV)).toBeNull()
    expect(queryHintOf(stepDebugStatus(input(LABEL), preview({
      participants: [partRow({ identity: null, source: null, account: null })],
    })), ENV)).toBeNull()

    const ok = queryHintOf(stepDebugStatus(input(LABEL), preview({
      participants: [partRow({ identity: 'qa-maker', source: 'exec_config', account })],
    })), ENV)!
    expect(ok).toEqual({
      text: 'SIT · maker01', tone: 'ok',
      title: '取数将用:环境 SIT · 身份条目 qa-maker(执行配置的映射) · 账户 maker01',
    })
    const temp = queryHintOf(stepDebugStatus(input(LABEL), preview({
      participants: [partRow({ identity: 'qa-temp', source: 'request_override', account })],
    })), ENV)!
    expect(temp.title).toContain('(调试期临时指定)')
    const direct = queryHintOf(stepDebugStatus(input('qa-direct'), preview({
      auths: { 'qa-direct': { bindingId: 5, system: SVC, envId: 1, isDefault: false, username: 'u5' } },
    })), ENV)!
    expect(direct.title).toContain('(步骤直引)')
  })

  it('身份算数、账户取不到:小字点黄「环境未知 · 取不到账户」', () => {
    const hint = queryHintOf(stepDebugStatus(input(LABEL), preview({
      participants: [partRow({ identity: 'qa-maker', source: 'exec_config', account: null })],
    })), ENV)!
    expect(hint.text).toBe('环境未知 · 取不到账户')
    expect(hint.tone).toBe('gap')
    expect(hint.title).toContain('所选凭证池里取不到账户')
  })
})

describe('debugConditionsKey(调试条件的指纹)', () => {
  const base = { execChoice: '', credentialSource: 'personal', overrides: [] }
  it('同一组调整换个先后是同一份条件;执行配置 / 凭证来源 / 调整的条目变了都是另一份', () => {
    const a = { key: 'maker', service: SVC, identity: 'qa-a' }
    const b = { key: 'auditor', service: SVC, identity: 'qa-b' }
    expect(debugConditionsKey({ ...base, overrides: [a, b] }))
      .toBe(debugConditionsKey({ ...base, overrides: [b, a] }))
    expect(debugConditionsKey({ ...base, overrides: [a] }))
      .not.toBe(debugConditionsKey({ ...base, overrides: [{ ...a, identity: 'other' }] }))
    expect(debugConditionsKey(base)).not.toBe(debugConditionsKey({ ...base, execChoice: '7' }))
    expect(debugConditionsKey(base)).not.toBe(debugConditionsKey({ ...base, credentialSource: 'project' }))
  })
})
