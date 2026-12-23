/**
 * utils/run-precheck —— 预检入参、可跑判定、执行配置选择的纯函数(第三步
 * 第二片;台账 §3.141)。执行器的队列与编排页的运行弹窗共用这一份:
 * - 选择器的值 → 请求键('' 两个键都不带;project_default / 配置行 id 互斥);
 * - 预检入参与发起同源:绑定空也显式带 {},凭证来源恒带,方案版本成对,
 *   执行配置的两个键来自调用方或 opts;
 * - 方案指纹含方案固定的执行配置(换了固定的行,结论要重算);
 * - 可跑判定 = schemeValid 且没有硬门信号,缺槽与歧义按所选凭证池判。
 */
import { describe, it, expect } from 'vitest'
import {
  EXEC_CHOICE_FOLLOW, EXEC_CHOICE_PROJECT_DEFAULT, buildPrecheckItem,
  effectiveConfigLabel, execChoiceToRequest, hasGateSignals, isRunnableResult,
  schemeSig, selectedVersion,
} from '@/utils/run-precheck'
import type { PrecheckResult, SchemeV2 } from '@/api/scenario-composer'

const scheme = (over: Partial<SchemeV2> = {}): SchemeV2 => ({
  schemeId: 'rs-1', name: '冒烟', isDefault: false,
  dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
  options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
  ...over,
})

const result = (over: Partial<PrecheckResult> = {}): PrecheckResult => ({
  scenarioId: 'sc-1', schemeId: 'rs-1', found: true, schemeFound: true,
  schemeValid: true, deadDatasetIds: [], danglingEntryIds: [], unboundServices: [],
  ...over,
})

describe('execChoiceToRequest · 选择器的值 → 请求键', () => {
  it("'' = 跟随:两个键都不带(后端按 方案固定 > 项目默认 解析)", () => {
    expect(EXEC_CHOICE_FOLLOW).toBe('')
    expect(execChoiceToRequest('')).toEqual({})
  })

  it('project_default = 明确跟随项目默认,压过方案固定', () => {
    expect(EXEC_CHOICE_PROJECT_DEFAULT).toBe('project_default')
    expect(execChoiceToRequest('project_default')).toEqual({ execConfigMode: 'project_default' })
  })

  it('配置行 id → execConfigId(与 execConfigMode 互斥,不同发)', () => {
    expect(execChoiceToRequest('12')).toEqual({ execConfigId: 12 })
    expect(execChoiceToRequest('12')).not.toHaveProperty('execConfigMode')
  })

  it('认不出的值按「跟随」处理,不发坏请求', () => {
    expect(execChoiceToRequest('abc')).toEqual({})
    expect(execChoiceToRequest('0')).toEqual({})
    expect(execChoiceToRequest('-3')).toEqual({})
  })
})

describe('buildPrecheckItem · 预检入参与发起同源', () => {
  it('绑定空也显式带 {};凭证来源恒带(个人 = personal)', () => {
    expect(buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      opts: { schemeId: 'rs-1', schemeName: '冒烟' },
    })).toEqual({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      serviceBindings: {}, credentialSource: 'personal',
    })
  })

  it('绑定与凭证来源取自发起的那一份', () => {
    const item = buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      opts: {
        schemeId: 'rs-1', schemeName: '冒烟',
        serviceBindings: { fin: { alias: 'qa1' } }, credentialSource: 'project',
      },
    })
    expect(item.serviceBindings).toEqual({ fin: { alias: 'qa1' } })
    expect(item.credentialSource).toBe('project')
  })

  it('执行配置的两个键:调用方单独给(执行器启动条的值)', () => {
    expect(buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1', opts: { schemeId: 'rs-1', schemeName: 'x' },
      execConfigId: 8,
    })).toMatchObject({ execConfigId: 8 })
    expect(buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1', opts: { schemeId: 'rs-1', schemeName: 'x' },
      execConfigMode: 'project_default',
    })).toMatchObject({ execConfigMode: 'project_default' })
  })

  it('执行配置的两个键:已经在 opts 里(弹窗的载荷带着它们)', () => {
    expect(buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      opts: { schemeId: 'rs-1', schemeName: 'x', execConfigId: 5 },
    })).toMatchObject({ execConfigId: 5 })
    expect(buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      opts: { schemeId: 'rs-1', schemeName: 'x', execConfigMode: 'project_default' },
    })).toMatchObject({ execConfigMode: 'project_default' })
  })

  it('方案固定了执行配置时入参不带键 —— 后端按 schemeId 自己读', () => {
    const item = buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      opts: { schemeId: 'rs-1', schemeName: 'x' }, scheme: scheme({ execConfigId: 9 }),
    })
    expect(item).not.toHaveProperty('execConfigId')
    expect(item).not.toHaveProperty('execConfigMode')
  })

  it('方案版本 = 实体 + 修订,两样都有才带(后端要求成对)', () => {
    const both = buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1', opts: { schemeId: 'rs-1', schemeName: 'x' },
      scheme: scheme({ revision: 3, schemeUid: 'u-1' }),
    })
    expect(both).toMatchObject({ expectedRevision: 3, expectedSchemeUid: 'u-1' })
    const revOnly = buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1', opts: { schemeId: 'rs-1', schemeName: 'x' },
      scheme: scheme({ revision: 3 }),
    })
    expect(revOnly).not.toHaveProperty('expectedRevision')
    expect(selectedVersion(undefined)).toEqual({})
    expect(selectedVersion(scheme({ schemeUid: 'u-1' }))).toEqual({})
  })

  it('请求级的临时调整(第三步第三片,Q05):与发起请求同一份,给了才带;带的是拷贝', () => {
    const over = [{ key: 'maker', service: 'pay-service', identity: 'qa-temp' }]
    const item = buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      opts: { schemeId: 'rs-1', schemeName: 'x', participantOverrides: over },
    })
    expect(item.participantOverrides).toEqual(over)
    expect(item.participantOverrides).not.toBe(over)
    const none = buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      opts: { schemeId: 'rs-1', schemeName: 'x', participantOverrides: [] },
    })
    expect(none).not.toHaveProperty('participantOverrides')
  })
})

describe('schemeSig · 方案的内容指纹', () => {
  it('名字、修订、固定的执行配置、组合、绑定任一变化都是「改过」', () => {
    const base = schemeSig(scheme())
    expect(schemeSig(scheme())).toBe(base)                       // 同内容同指纹
    expect(schemeSig(scheme({ name: '改名' }))).not.toBe(base)
    expect(schemeSig(scheme({ revision: 2 }))).not.toBe(base)
    expect(schemeSig(scheme({ execConfigId: 4 }))).not.toBe(base)
    expect(schemeSig(scheme({ accountComboId: 2 }))).not.toBe(base)
    expect(schemeSig(scheme({ serviceBindings: { fin: { alias: 'a' } } }))).not.toBe(base)
  })
})

describe('isRunnableResult / hasGateSignals · 可跑判定', () => {
  it('没有结论 = 不可跑(没有结论的不会发起)', () => {
    expect(isRunnableResult(null, 'personal')).toBe(false)
    expect(isRunnableResult(undefined, 'personal')).toBe(false)
  })

  it('schemeValid=false = 不可跑(后端带着硬门会拒的信号时就是 false)', () => {
    expect(isRunnableResult(result({ schemeValid: false }), 'personal')).toBe(false)
    expect(isRunnableResult(result(), 'personal')).toBe(true)
  })

  it('配着旧后端(软口径:schemeValid 仍为 true)也按未过处理', () => {
    expect(isRunnableResult(result({ unboundServices: ['fin'] }), 'personal')).toBe(false)
    expect(isRunnableResult(result({ envMixed: true }), 'personal')).toBe(false)
    expect(isRunnableResult(result({ envUnspecified: true }), 'personal')).toBe(false)
    expect(isRunnableResult(result({ loginMissing: [{ alias: 'a', system: 's', envId: 1 }] }), 'personal')).toBe(false)
    expect(isRunnableResult(result({ notCircled: ['a'] }), 'personal')).toBe(false)
  })

  it('缺槽与歧义按所选凭证池判:选了项目凭证,个人池缺什么与这次执行无关', () => {
    const p = result({ missingAuths: ['a'], ambiguousAuths: ['b'] })
    expect(hasGateSignals(p, 'personal')).toBe(true)
    expect(hasGateSignals(p, 'project')).toBe(false)
    const q = result({ projectMissingAuths: ['a'] })
    expect(hasGateSignals(q, 'project')).toBe(true)
    expect(hasGateSignals(q, 'personal')).toBe(false)
  })
})

describe('effectiveConfigLabel · 这次生效的是哪一份、由谁定', () => {
  const rows = [
    { id: 1, name: '常设', isDefault: true, revision: 0, systems: [] },
    { id: 2, name: '我的 SIT', isDefault: false, revision: 0, systems: [] },
  ]

  it('四种来源各一句;行名在清单里找', () => {
    expect(effectiveConfigLabel('scheme', 2, rows)).toBe('方案固定 · 我的 SIT')
    expect(effectiveConfigLabel('personal', 2, rows)).toBe('我的配置 · 我的 SIT')
    expect(effectiveConfigLabel('project', 1, rows)).toBe('项目配置 · 常设')
    expect(effectiveConfigLabel('project_default', 1, rows)).toBe('跟随项目默认 · 常设')
  })

  it('项目没有默认配置 / 无配置 / 清单里找不到的行', () => {
    expect(effectiveConfigLabel('project_default', null, rows)).toBe('跟随项目默认(项目没有默认配置)')
    expect(effectiveConfigLabel(null, null, rows)).toBe('不带执行配置')
    expect(effectiveConfigLabel(undefined, undefined, rows)).toBe('不带执行配置')
    expect(effectiveConfigLabel('scheme', 77, rows)).toBe('方案固定 · 配置 #77')
  })
})
