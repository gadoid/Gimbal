/**
 * utils/config-candidates —— 从当前执行配置提取「参与者 × 服务」的候选(改造计划
 * S07;收敛稿 §2.2 第 2～3 条;台账 §3.198)。
 *
 *  - 选择器的值 → 那一行配置(跟随 = 项目默认行;显式 = 清单里那一行);
 *  - 一套配置在一个服务上的生效参与者映射(直接条目 / 引用条目展开);
 *  - 候选 = 映射里的键,去掉场景已在这个服务上声明的(同一键只显示一次)。
 */
import { describe, it, expect } from 'vitest'
import {
  configCandidates, currentConfigOf, mappingFor,
} from '@/utils/config-candidates'
import type { ExecConfigRow, SystemSubConfig } from '@/api/execConfigs'
import type { ParticipantComboRow } from '@/api/accountCombos'
import type { ScenarioParticipant } from '@/types/plate'

const sys = (service: string, over: Partial<SystemSubConfig> = {}): SystemSubConfig => ({
  service, bindings: {}, carryOverrides: {}, ...over,
})
const row = (id: number, name: string, systems: SystemSubConfig[], isDefault = false): ExecConfigRow => (
  { id, name, isDefault, revision: 1, systems }
)
const combo = (id: number, entries: Array<[string, Record<string, string>]>): ParticipantComboRow => ({
  id, projectId: 7, name: `组合 ${id}`, description: '', isDefault: false, revision: 1,
  referenceCount: 0, kind: 'participant', system: 'fin',
  entries: entries.map(([service, participants]) => ({ service, participants })),
})

const PROJECT = [
  row(9, '北京标准回归', [
    sys('fin.order', { participants: { creator: 'erp-maker', auditor: 'erp-auditor' } }),
    sys('fin.audit', { mode: 'reference', comboRef: 2, overrides: { auditor: 'erp-auditor-2' } }),
  ], true),
  row(4, '上海标准回归', [sys('fin.order', { participants: { keeper: 'wms-keeper' } })]),
]
const PERSONAL = [row(3, '我的回归', [sys('fin.order', { participants: { maker: 'qa-maker' } })], true)]
const COMBOS = [combo(2, [['fin.audit', { creator: 'erp-maker', auditor: 'erp-auditor' }]])]

describe('currentConfigOf · 选择器的值 → 那一行配置', () => {
  it('跟随 / project_default = 项目默认行(我的配置有默认也不算);项目没有默认 = null', () => {
    expect(currentConfigOf('', { personal: PERSONAL, project: PROJECT })?.id).toBe(9)
    expect(currentConfigOf('project_default', { personal: PERSONAL, project: PROJECT })?.id).toBe(9)
    expect(currentConfigOf('', { personal: PERSONAL })?.id ?? null).toBeNull()
    expect(currentConfigOf('', { personal: PERSONAL, project: [PROJECT[1]] })).toBeNull()
  })

  it('显式 = 两份清单里那一行(项目在前);不在清单里 / 认不出 = null', () => {
    expect(currentConfigOf('3', { personal: PERSONAL, project: PROJECT })?.id).toBe(3)
    expect(currentConfigOf('4', { personal: PERSONAL, project: PROJECT })?.id).toBe(4)
    expect(currentConfigOf('77', { personal: PERSONAL, project: PROJECT })).toBeNull()
    expect(currentConfigOf('abc', { personal: PERSONAL, project: PROJECT })).toBeNull()
  })
})

describe('mappingFor · 一套配置在一个服务上的生效参与者映射', () => {
  it('直接条目:键 → 身份条目名,保持配置里的顺序;服务没有条目 = null', () => {
    const m = mappingFor(PROJECT[0], COMBOS, 'fin.order')
    expect(m?.mapping).toEqual({ creator: 'erp-maker', auditor: 'erp-auditor' })
    expect(Object.keys(m!.sources)).toEqual(['creator', 'auditor'])
    expect(m?.sources).toEqual({ creator: 'direct', auditor: 'direct' })
    expect(mappingFor(PROJECT[0], COMBOS, 'wms.in')).toBeNull()
    expect(mappingFor(null, COMBOS, 'fin.order')).toBeNull()
  })

  it('引用条目 = 组合在该服务上的映射 ∪ 有效覆盖;孤立的覆盖不并(与后端装载同口径)', () => {
    const m = mappingFor(PROJECT[0], COMBOS, 'fin.audit')
    expect(m?.mapping).toEqual({ creator: 'erp-maker', auditor: 'erp-auditor-2' })
    expect(m?.sources).toEqual({ creator: 'inherited', auditor: 'overridden' })
    expect(m?.unavailable).toBe(false)
  })

  it('引用的组合读不到(清单为空 / 组合已删):这一条不出候选,标 unavailable;不是引用条目不受影响', () => {
    const m = mappingFor(PROJECT[0], [], 'fin.audit')
    expect(m?.mapping).toEqual({})
    expect(m?.unavailable).toBe(true)
    expect(mappingFor(PROJECT[0], [], 'fin.order')?.unavailable).toBe(false)
    expect(mappingFor(PROJECT[0], null, 'fin.audit')?.unavailable).toBe(true)
  })

  it('引用的组合不再是参与者组合(原有组合):同 unavailable', () => {
    const legacy = { ...COMBOS[0], kind: 'service_alias' as const,
      entries: [{ service: 'fin.audit', alias: 'erp-maker' }] }
    const m = mappingFor(PROJECT[0], [legacy as unknown as ParticipantComboRow], 'fin.audit')
    expect(m?.unavailable).toBe(true)
    expect(m?.mapping).toEqual({})
  })
})

describe('configCandidates · 候选(同一键只显示一次)', () => {
  const declared: ScenarioParticipant[] = [
    { key: 'creator', display: '制单人', services: { 'fin.order': 'p-creator-fin-order' } },
  ]

  it('映射里的键逐个成候选(带身份条目与来源);场景已在这个服务上声明的键不再列', () => {
    const r = configCandidates(PROJECT[0], COMBOS, 'fin.order', declared)
    expect(r.candidates).toEqual([
      { key: 'auditor', identity: 'erp-auditor', source: 'direct', declaredElsewhere: false, keyOk: true },
    ])
    expect(r.unavailable).toBe(false)
  })

  it('场景在别的服务上声明过同一个键:仍是候选,标 declaredElsewhere(选它 = 同一个人复用)', () => {
    const r = configCandidates(PROJECT[0], COMBOS, 'fin.audit', [
      { key: 'auditor', display: '审核人', services: { 'fin.order': 'p-auditor-fin-order' } },
    ])
    expect(r.candidates.map((c) => [c.key, c.declaredElsewhere])).toEqual([
      ['creator', false], ['auditor', true],
    ])
  })

  it('没有当前配置 / 没有服务 / 配置在这个服务上没有条目 = 没有候选', () => {
    expect(configCandidates(null, COMBOS, 'fin.order', []).candidates).toEqual([])
    expect(configCandidates(PROJECT[0], COMBOS, '', []).candidates).toEqual([])
    expect(configCandidates(PROJECT[0], COMBOS, 'wms.in', []).candidates).toEqual([])
  })

  it('键不合参与者键的形态(存量脏数据):列出来但标 keyOk = false,页面不让选', () => {
    const dirty = row(5, '脏', [sys('fin.order', { participants: { 'bad-key': 'x', ok_key: 'y' } })])
    expect(configCandidates(dirty, [], 'fin.order', []).candidates.map((c) => [c.key, c.keyOk]))
      .toEqual([['bad-key', false], ['ok_key', true]])
  })
})
