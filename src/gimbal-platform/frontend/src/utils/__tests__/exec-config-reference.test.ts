/** 执行配置引用参与者组合的纯函数(第四步第三片;台账 §3.180):继承映射、
 *  可引用的候选、继承 / 覆盖 / 孤立的展示行、切换前对比、本地校验、请求体的
 *  三个键、另存为个人配置时的展开、提取为组合的缺省名 —— 口径与后端
 *  services/account_combo.py 的 validate_combo_references / resolve_reference
 *  同一道。 */
import { describe, it, expect } from 'vitest'
import {
  combosForService, effectiveMappingOf, expandReferenceEntries, extractNameOf,
  inheritedOf, planSwitchToReference, refItems, referenceEntryError, referenceKeys,
} from '@/utils/exec-config-reference'
import type { ParticipantComboRow } from '@/api/accountCombos'
import type { SystemSubConfig } from '@/api/execConfigs'

function comboOf(id: number, over: Partial<ParticipantComboRow> = {}): ParticipantComboRow {
  return {
    id, projectId: 7, name: `组合${id}`, description: '', isDefault: false,
    revision: 1, kind: 'participant', system: 'ERP',
    entries: [{ service: 'erp-order', participants: { maker: 'erp-a', auditor: 'erp-b' } }],
    referenceCount: 0, configReferenceCount: 0,
    ...over,
  }
}

describe('inheritedOf / combosForService —— 组合在本服务上给了什么、哪些组合可引', () => {
  it('继承映射 = 组合里该服务的参与者映射;组合不在 / 没有这个服务 = null', () => {
    const c = comboOf(1, { entries: [
      { service: 'erp-order', participants: { maker: 'erp-a' } },
      { service: 'erp-stock', participants: { keeper: 'erp-k' } },
    ] })
    expect(inheritedOf(c, 'erp-order')).toEqual({ maker: 'erp-a' })
    expect(inheritedOf(c, 'erp-stock')).toEqual({ keeper: 'erp-k' })
    expect(inheritedOf(c, 'crm')).toBeNull()
    expect(inheritedOf(undefined, 'erp-order')).toBeNull()
    // 不是参与者组合那一代的行(接口按 kind 取,这里兜底):不当作可继承
    expect(inheritedOf({ ...c, kind: 'service_alias' } as unknown as ParticipantComboRow, 'erp-order'))
      .toBeNull()
  })

  it('候选 = 含这个服务条目的参与者组合,按名称排(码位序)', () => {
    const list = [
      comboOf(2, { name: '乙', entries: [{ service: 'erp-stock', participants: { k: 'x' } }] }),
      comboOf(3, { name: '丙' }),
      comboOf(1, { name: '甲' }),
      comboOf(4, { name: 'AA' }),
    ]
    expect(combosForService(list, 'erp-order').map((c) => c.name)).toEqual(['AA', '丙', '甲'])
    expect(combosForService(list, 'crm')).toEqual([])
  })
})

describe('refItems / effectiveMappingOf —— 继承 × 覆盖', () => {
  const inherited = { maker: 'erp-a', auditor: 'erp-b' }

  it('组合里的参与者按顺序在前(继承 / 已覆盖),孤立的覆盖键排在其后', () => {
    expect(refItems(inherited, { auditor: 'erp-b2', ghost: 'x' })).toEqual([
      { key: 'maker', inherited: 'erp-a', override: null, state: 'inherited' },
      { key: 'auditor', inherited: 'erp-b', override: 'erp-b2', state: 'overridden' },
      { key: 'ghost', inherited: null, override: 'x', state: 'orphaned' },
    ])
  })

  it('组合不可用:覆盖全部按孤立处理(运行时整个条目不生效)', () => {
    expect(refItems(null, { auditor: 'erp-b2' })).toEqual([
      { key: 'auditor', inherited: null, override: 'erp-b2', state: 'orphaned' },
    ])
  })

  it('生效映射 = 组合映射 ∪ 有效覆盖;孤立的覆盖不并', () => {
    expect(effectiveMappingOf(inherited, { auditor: 'erp-b2', ghost: 'x' }))
      .toEqual({ maker: 'erp-a', auditor: 'erp-b2' })
    expect(effectiveMappingOf(null, { auditor: 'erp-b2' })).toEqual({})
  })
})

describe('planSwitchToReference —— 切换前对比(直接 → 引用 / 换组合)', () => {
  it('相同的不写覆盖;冲突的留作覆盖(生效映射不变);仅本配置的留不住、仅组合的是新增', () => {
    const plan = planSwitchToReference(
      { maker: 'erp-a', auditor: 'erp-b2', clerk: 'erp-c' },
      { maker: 'erp-a', auditor: 'erp-b', finance: 'erp-f' })
    expect(plan.same).toEqual(['maker'])
    expect(plan.kept).toEqual([{ key: 'auditor', mine: 'erp-b2', combo: 'erp-b' }])
    expect(plan.lost).toEqual(['clerk'])
    expect(plan.added).toEqual(['finance'])
    expect(plan.overrides).toEqual({ auditor: 'erp-b2' })
  })

  it('完全一致:没有覆盖、没有得失(提取后改为引用就是这一种)', () => {
    const plan = planSwitchToReference({ maker: 'erp-a' }, { maker: 'erp-a' })
    expect(plan).toEqual({ same: ['maker'], kept: [], lost: [], added: [], overrides: {} })
  })
})

describe('referenceKeys / referenceEntryError —— 请求体的键与本地校验', () => {
  it('引用条目带 mode + comboRef;空覆盖不带 overrides 键(与后端存储形状一致)', () => {
    expect(referenceKeys(7, {})).toEqual({ mode: 'reference', comboRef: 7 })
    expect('overrides' in referenceKeys(7, {})).toBe(false)
    expect(referenceKeys(7, { maker: 'x' }))
      .toEqual({ mode: 'reference', comboRef: 7, overrides: { maker: 'x' } })
  })

  const ready = ['ready', [comboOf(7, { name: '标准组' })] as ParticipantComboRow[]] as const

  it('没问题 = 空串;清单没取到(loading / error)时不拦 —— 后端是闸', () => {
    expect(referenceEntryError(
      { service: 'erp-order', comboRef: 7, overrides: { maker: 'erp-x' } }, ready[1], 'ready', 1)).toBe('')
    expect(referenceEntryError(
      { service: 'erp-order', comboRef: 7, overrides: { ghost: 'x' } }, [], 'error', 1)).toBe('')
    expect(referenceEntryError(
      { service: 'erp-order', comboRef: 7, overrides: { ghost: 'x' } }, [], 'loading', 1)).toBe('')
    // 清单没取到也查得出「选没选组合」
    expect(referenceEntryError(
      { service: 'erp-order', comboRef: 0, overrides: {} }, [], 'loading', 1))
      .toBe('第 1 个服务条目选了「引用参与者组合」,但还没选组合')
  })

  it('没选组合 / 组合不在清单 / 组合没有本服务 / 孤立的覆盖,各点名列', () => {
    expect(referenceEntryError(
      { service: 'erp-order', comboRef: 0, overrides: {} }, ready[1], 'ready', 2))
      .toBe('第 2 个服务条目选了「引用参与者组合」,但还没选组合')
    expect(referenceEntryError(
      { service: 'erp-order', comboRef: 9, overrides: {} }, ready[1], 'ready', 1))
      .toBe('第 1 个服务条目引用的参与者组合 #9 不存在,或不是本项目的组合 —— 改选其他组合,或解除引用')
    expect(referenceEntryError(
      { service: 'crm', comboRef: 7, overrides: {} }, ready[1], 'ready', 3))
      .toBe('第 3 个服务条目引用的组合「标准组」没有服务 crm 的参与者映射 —— 这一条运行时全部落缺口;改选其他组合,或解除引用')
    expect(referenceEntryError(
      { service: 'erp-order', comboRef: 7, overrides: { ghost: 'x', phantom: 'y', maker: 'erp-x' } },
      ready[1], 'ready', 1))
      .toBe('第 1 个服务条目对参与者「ghost、phantom」的覆盖已失效:组合「标准组」在服务 erp-order 上已经没有这些参与者 —— 删掉这些覆盖,或让组合加回')
  })
})

describe('expandReferenceEntries —— 另存为个人配置时展开成直接配置', () => {
  const systems: SystemSubConfig[] = [
    { service: 'erp-order', bindings: {}, carryOverrides: {}, mode: 'reference', comboRef: 7,
      overrides: { auditor: 'erp-b2' }, aliases: ['erp-a'] },
    { service: 'crm', bindings: { a: 'b' }, carryOverrides: {}, participants: { ops: 'crm-a' } },
    { service: 'wms', bindings: {}, carryOverrides: {}, mode: 'reference', comboRef: 9 },
  ]

  it('引用条目 → 直接配置(生效映射),三个键去掉、其余键原样;直接条目不动', () => {
    const { systems: out, unusable } = expandReferenceEntries(systems, [
      comboOf(7), comboOf(9, { entries: [{ service: 'wms', participants: { keeper: 'w-k' } }] }),
    ])
    expect(out).toEqual([
      { service: 'erp-order', bindings: {}, carryOverrides: {}, aliases: ['erp-a'],
        participants: { maker: 'erp-a', auditor: 'erp-b2' } },
      { service: 'crm', bindings: { a: 'b' }, carryOverrides: {}, participants: { ops: 'crm-a' } },
      { service: 'wms', bindings: {}, carryOverrides: {}, participants: { keeper: 'w-k' } },
    ])
    expect(unusable).toEqual([])
    // 输入不被改动
    expect(systems[0]).toMatchObject({ mode: 'reference', comboRef: 7 })
  })

  it('本次的临时调整(服务 → 参与者键 → 身份条目):组合里没声明的参与者也留得住 —— 个人配置是直接配置;底本里已失效的孤立覆盖照旧不并(自评审整改,台账 §3.182)', () => {
    const { systems: out, unusable } = expandReferenceEntries(systems, [
      comboOf(7), comboOf(9, { entries: [{ service: 'wms', participants: { keeper: 'w-k' } }] }),
    ], { 'erp-order': { temp: 'erp-t', maker: 'erp-x' }, crm: { ghost2: 'x' } })
    // temp 留住;组合里有的 maker 不在这里改(并进 overrides 是上游做的事)
    expect(out[0]).toMatchObject({ participants: { maker: 'erp-a', auditor: 'erp-b2', temp: 'erp-t' } })
    expect(out[0]).not.toHaveProperty('mode')
    // 直接条目不吃这份调整(上游已并进它的 participants)
    expect(out[1]).toMatchObject({ participants: { ops: 'crm-a' } })
    expect(unusable).toEqual([])
  })

  it('组合不可用(不在清单 / 没有本服务)的条目留在 unusable 里、原样不动 —— 调用方据此拦下', () => {
    const { systems: out, unusable } = expandReferenceEntries(systems, [comboOf(7)])
    expect(unusable).toEqual([
      { service: 'wms', comboId: 9, comboName: '#9' },
    ])
    expect(out[2]).toEqual(systems[2])
  })
})

describe('extractNameOf —— 提取为组合的缺省名', () => {
  it('「配置名 · 服务名」,总长截到 64', () => {
    expect(extractNameOf('北京回归', 'erp-order')).toBe('北京回归 · erp-order')
    expect(extractNameOf('x'.repeat(64), 'erp-order')).toHaveLength(64)
    expect(extractNameOf('x'.repeat(64), 'erp-order').endsWith(' · erp-order')).toBe(true)
  })
})
