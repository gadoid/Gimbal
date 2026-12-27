/**
 * precheckLines 里与参与者临时调整有关的文字与去处(第三步第三片,Q05;
 * 台账 §3.152):
 * - 参与者缺口那一行:运行弹窗里能就地补齐时(`ctx.canAdjustParticipants`),
 *   先给页内动作「就地补齐」,去执行配置的长久之计照旧给;执行器右栏没有
 *   这张表,文字与去处与此前一字不差;
 * - 临时调整不合法(contextError participant_override_invalid):按四种原因
 *   说明怎么办,不给外链,页内给「恢复」(contextErrorRestoresOverrides)。
 */
import { describe, it, expect } from 'vitest'
import {
  buildBlockingLines, contextErrorFixHref, contextErrorFixLabel, contextErrorRestoresOverrides,
  contextErrorText, type PrecheckLineItem, type RunnerLineCtx,
} from '@/views/runner/precheckLines'
import type { PrecheckResult } from '@/api/scenario-composer'

const SVC = 'pay-service'
const LABEL = 'p-maker-pay-service'
const GAP = [{ key: 'maker', display: '制单人', service: SVC, label: LABEL }]

function item(precheck: PrecheckResult, payload: PrecheckLineItem['payload'] = null): PrecheckLineItem {
  return {
    scenarioId: 'sc-1', schemeId: 'rs-def',
    schemes: [{ schemeId: 'rs-def', isDefault: true }], precheck,
    precheckCfgId: '', credentialSource: 'personal', payload,
  }
}
const base = (over: Partial<PrecheckResult> = {}): PrecheckResult => ({
  scenarioId: 'sc-1', schemeId: 'rs-def', found: true, schemeFound: true, schemeValid: false,
  deadDatasetIds: [], danglingEntryIds: [], unboundServices: [], ...over,
})
function ctx(canAdjust: boolean): RunnerLineCtx {
  return {
    isSelected: () => true, runProjectId: () => null, execConfigs: () => [],
    ...(canAdjust ? { canAdjustParticipants: () => true } : {}),
  }
}
const gapLine = (c: RunnerLineCtx) =>
  buildBlockingLines(item(base({ participantGaps: GAP })), c).find((l) => l.key === 'participants')!

describe('参与者缺口那一行', () => {
  it('能就地补齐(运行弹窗):页内动作 + 去执行配置的链接都在', () => {
    const line = gapLine(ctx(true))
    expect(line.action).toBe('fill-participants')
    expect(line.testid).toBe('runner-participant-gaps')
    expect(line.text).toBe('1 个参与者还没有匹配身份条目:制单人(maker)× pay-service — 发起会被拦(409)'
      + ' —— 在「参与者」里就地补齐(仅本次使用,不改执行配置),或去执行配置里为「参与者 × 服务」指定条目')
    expect(line.href).toBe('/profile/exec-configs')
    expect(line.link).toBe('去我的执行配置 ↗')
  })

  it('不能就地补齐(执行器右栏):文字与去处与此前一字不差,没有页内动作', () => {
    const line = gapLine(ctx(false))
    expect(line.action).toBeUndefined()
    expect(line.text).toBe('1 个参与者还没有匹配身份条目:制单人(maker)× pay-service — 发起会被拦(409);没显式选配置时用的是项目默认配置'
      + ' —— 显式选一套绑好了的执行配置,或新建一套并绑定(项目默认配置要项目管理员改)')
    expect(line.href).toBe('/profile/exec-configs')
  })

  it('方案固定了执行配置:能就地补齐时去处的链接仍是方案工作台', () => {
    const line = buildBlockingLines(
      item(base({ participantGaps: GAP, execConfigSource: 'scheme', execConfigId: 2 })), ctx(true),
    ).find((l) => l.key === 'participants')!
    expect(line.action).toBe('fill-participants')
    expect(line.href).toBe('/scenarios/sc-1/schemes?scheme=rs-def')
    expect(line.link).toBe('去方案工作台改固定 ↗')
  })

  it('孤立差异造成的缺口(第四步第一片):点明是配置里的覆盖失效了,长久之计是删掉这条差异或让组合加回参与者', () => {
    const orphan = [{ ...GAP[0]!, reason: 'override_orphaned' as const }]
    const line = buildBlockingLines(item(base({ participantGaps: orphan })), ctx(true))
      .find((l) => l.key === 'participants')!
    expect(line.action).toBe('fill-participants')          // 仅本次补齐照旧可用
    expect(line.text).toContain('制单人(maker)× pay-service 上配置里对它的覆盖已失效')
    expect(line.text).toContain('删掉对它的覆盖,或让组合加回这个参与者')
    // 不能就地补齐的那一面同样点明
    const plain = buildBlockingLines(item(base({ participantGaps: orphan })), ctx(false))
      .find((l) => l.key === 'participants')!
    expect(plain.text).toContain('配置里对它的覆盖已失效')
    // 没有这个原因的缺口:文字一字不差
    expect(gapLine(ctx(true)).text).not.toContain('覆盖已失效')
    expect(gapLine(ctx(false)).text).not.toContain('覆盖已失效')
  })
})

describe('临时调整不合法', () => {
  const invalid = (reason: string, message?: string) => item(base({
    contextError: { code: 'participant_override_invalid', reason, message } as PrecheckResult['contextError'],
  }))
  const tail = ' — 发起会被同样拒绝;换一个身份条目,或恢复为执行配置的映射'

  it('按原因说明(四种),后端的话跟在后面', () => {
    expect(contextErrorText(invalid('undeclared', '临时调整的参与者 nobody 在服务 pay-service 上不是场景声明的参与者')))
      .toBe('这一项临时调整对不上场景里的参与者(场景可能改过):临时调整的参与者 nobody 在服务 pay-service 上不是场景声明的参与者' + tail)
    expect(contextErrorText(invalid('duplicate', 'X'))).toBe('同一个参与者临时调整了两次、指向不同的条目:X' + tail)
    expect(contextErrorText(invalid('unreferenced', 'Y'))).toBe('调整的参与者没有被任何步骤引用,调整不生效(场景可能改过):Y' + tail)
    expect(contextErrorText(invalid('target', '本次的临时调整不可用: 参与者 maker(制单人)临时指定的身份条目 qa-temp 现在属于服务 other')))
      .toBe('临时指定的身份条目不可用:本次的临时调整不可用: 参与者 maker(制单人)临时指定的身份条目 qa-temp 现在属于服务 other' + tail)
    // 后端没给话、码也不认识:不崩
    expect(contextErrorText(invalid('', undefined))).toMatch(/^临时调整不合法:/)
  })

  it('不给外链;页内给「恢复」只认这一个码', () => {
    const it_ = invalid('target')
    expect(contextErrorFixHref(it_)).toBeNull()
    expect(contextErrorRestoresOverrides(it_)).toBe(true)
    expect(contextErrorRestoresOverrides(item(base({ participantGaps: GAP })))).toBe(false)
    // 其余码的去处不受影响
    expect(contextErrorFixHref(item(base({ contextError: { code: 'participant_binding_stale' } })))).toBe('/profile/exec-configs')
    expect(contextErrorFixLabel(item(base({ contextError: { code: 'participant_binding_stale' } })))).toBe('去执行配置里重新绑定 ↗')
  })
})

describe('引用的参与者组合用不了(第四步第一片;自评审整改,台账 §3.182)', () => {
  const unusable = (message?: string) => item(base({
    contextError: {
      code: 'exec_config_combo_unusable', service: SVC, comboId: 9, message,
    } as PrecheckResult['contextError'],
  }))

  it('文字:后端的话已点名哪套配置、哪个服务、哪份组合、怎么办 —— 原样带出,不接「检查绑定与凭证来源」', () => {
    const msg = '执行配置「北京回归」(#21)在服务 pay-service 上引用的参与者组合 #9 已不存在:请把该条目改回直接配置,或改引用其他参与者组合'
    expect(contextErrorText(unusable(msg))).toBe(msg + ' — 发起会被同样拒绝')
    expect(contextErrorText(unusable(msg))).not.toContain('检查绑定与凭证来源')
    // 后端没给话:兜底一句,同样不说「检查绑定与凭证来源」
    expect(contextErrorText(unusable())).toBe('执行配置引用的参与者组合用不了 — 发起会被同样拒绝')
  })

  it('去处:执行配置页;页内「恢复临时调整」不认这个码;其余码的去处不受影响', () => {
    expect(contextErrorFixHref(unusable())).toBe('/profile/exec-configs')
    expect(contextErrorFixLabel(unusable())).toBe('去执行配置里改这一条 ↗')
    expect(contextErrorRestoresOverrides(unusable())).toBe(false)
    expect(contextErrorFixLabel(item(base({ contextError: { code: 'participant_binding_stale' } }))))
      .toBe('去执行配置里重新绑定 ↗')
  })
})
