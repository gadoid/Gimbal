/**
 * exec-config-matrix.test.ts — 执行配置「矩阵预览」的纯函数(第四步第四片;台账
 * §3.181;页面稿 P05 操作表「切换矩阵」、优化点 8;需求稿 §2.1 的贯穿例子)。
 *
 *  · 映射层:编辑器条目(草稿)→ 每个基础服务的「参与者 → 条目」行,带 直接 / 继承 /
 *    覆盖 / 覆盖已失效;引用不可用的几种进「共享资源的缺项」;
 *  · 成表:按系统聚成列(不在主档的服务自成一组),行 = 参与者,格内一行一个基础服务;
 *  · 场景层:验证场景的预览回包 → 每格 无需使用 / 已匹配 / 待匹配,场景用到的参与者与
 *    系统补进行列,「使用 N 项,共 M 项」。
 */
import { describe, it, expect } from 'vitest'
import {
  applyScenario, buildMatrix, foldInitial, matrixSourceOf,
  type MatrixEntryInput,
} from '@/utils/exec-config-matrix'
import type { ParticipantComboRow } from '@/api/accountCombos'
import type { PreviewParticipant } from '@/api/runs'

function comboOf(id: number, over: Partial<ParticipantComboRow> = {}): ParticipantComboRow {
  return {
    id, projectId: 7, name: `组合${id}`, description: '', isDefault: false,
    revision: 1, kind: 'participant', system: 'ERP',
    entries: [{ service: 'fin-service', participants: { maker: 'erp-a', auditor: 'erp-b' } }],
    referenceCount: 0, configReferenceCount: 0,
    ...over,
  }
}
const COMBO = comboOf(7, { name: '标准组' })

/** 服务 → 系统(主档);不在表里的 = 不在主档 */
const SYSTEM_OF = (s: string): string | null => ({
  'crm-order': 'CRM',
  'fin-service': 'ERP', 'fin-order': 'ERP', 'fin-stock': 'ERP',
  'wms-stock': 'WMS',
} as Record<string, string>)[s] ?? null
const CATALOG = new Set(['crm-order', 'fin-service', 'fin-stock', 'wms-stock'])

const off = { on: false, comboId: 0, overrides: {} }
const ENTRIES: MatrixEntryInput[] = [
  { service: 'crm-order', direct: { maker: 'crm-a' }, ref: off },
  { service: 'fin-service', direct: {}, ref: { on: true, comboId: 7, overrides: { maker: 'erp-a2' } } },
  { service: 'wms-stock', direct: { keeper: 'wms-k' }, ref: off },
]

describe('matrixSourceOf —— 映射层:每个基础服务上的行与问题', () => {
  it('直接配置 → 直接行;引用 → 继承行、覆盖行;映射数只算生效的', () => {
    const src = matrixSourceOf(ENTRIES, [COMBO], 'ready')
    expect(src.services.map((s) => s.service)).toEqual(['crm-order', 'fin-service', 'wms-stock'])
    expect(src.services[0].lines).toEqual([{ key: 'maker', identity: 'crm-a', state: 'direct' }])
    expect(src.services[1].lines).toEqual([
      { key: 'maker', identity: 'erp-a2', state: 'overridden' },
      { key: 'auditor', identity: 'erp-b', state: 'inherited' },
    ])
    expect(src.services[1].refCombo).toBe('标准组')
    expect(src.services[2].lines).toEqual([{ key: 'keeper', identity: 'wms-k', state: 'direct' }])
    expect(src.mappedCount).toBe(4)          // crm 1 + erp 2 + wms 1
    expect(src.issues).toEqual([])
  })

  it('失效的覆盖(组合里没有这个参与者):标红留行、不进映射数、进共享资源的缺项', () => {
    const src = matrixSourceOf([{
      service: 'fin-service', direct: {},
      ref: { on: true, comboId: 7, overrides: { maker: 'erp-a2', ghost: 'erp-x' } },
    }], [COMBO], 'ready')
    expect(src.services[0].lines).toEqual([
      { key: 'maker', identity: 'erp-a2', state: 'overridden' },
      { key: 'auditor', identity: 'erp-b', state: 'inherited' },
      { key: 'ghost', identity: 'erp-x', state: 'orphaned' },
    ])
    expect(src.mappedCount).toBe(2)
    expect(src.issues).toHaveLength(1)
    expect(src.issues[0].kind).toBe('orphaned')
    expect(src.issues[0].service).toBe('fin-service')
    expect(src.issues[0].message).toContain('ghost')
    expect(src.issues[0].message).toContain('第 1 个服务条目')
  })

  it('选了引用还没选组合 / 组合不在清单 / 组合没有本服务:没有行,各成一条缺项', () => {
    const none = matrixSourceOf([{ service: 'fin-service', direct: {}, ref: { on: true, comboId: 0, overrides: {} } }], [COMBO], 'ready')
    expect(none.services[0].lines).toEqual([])
    expect(none.issues.map((i) => i.kind)).toEqual(['no-combo'])

    const gone = matrixSourceOf([{ service: 'fin-service', direct: {}, ref: { on: true, comboId: 9, overrides: {} } }], [COMBO], 'ready')
    expect(gone.issues.map((i) => i.kind)).toEqual(['combo-missing'])
    expect(gone.issues[0].message).toContain('#9')

    const noSvc = matrixSourceOf(
      [{ service: 'wms-stock', direct: {}, ref: { on: true, comboId: 7, overrides: {} } }], [COMBO], 'ready')
    expect(noSvc.issues.map((i) => i.kind)).toEqual(['no-service'])
    expect(noSvc.issues[0].message).toContain('这一条运行时全部落缺口')
    expect(noSvc.services[0].refCombo).toBe('标准组')
  })

  it('组合清单没取到(加载中 / 读取失败):引用条目的继承行待定,什么都不判', () => {
    for (const state of ['loading', 'error'] as const) {
      const src = matrixSourceOf([{
        service: 'fin-service', direct: {},
        ref: { on: true, comboId: 9, overrides: { ghost: 'x' } },
      }], [], state)
      expect(src.services[0].lines).toEqual([])
      expect(src.services[0].unknown).toBe(true)
      expect(src.issues).toEqual([])
    }
    // 没选组合与清单取没取到无关,照样点出来
    const none = matrixSourceOf([{ service: 'fin-service', direct: {}, ref: { on: true, comboId: 0, overrides: {} } }], [], 'error')
    expect(none.issues.map((i) => i.kind)).toEqual(['no-combo'])
  })
})

describe('buildMatrix —— 参与者 × 系统', () => {
  it('列 = 系统(按首次出现的顺序),列内列出基础服务;行 = 参与者;格内一行一个基础服务', () => {
    const m = buildMatrix(matrixSourceOf(ENTRIES, [COMBO], 'ready'), SYSTEM_OF)
    expect(m.columns.map((c) => [c.key, c.services])).toEqual([
      ['CRM', ['crm-order']], ['ERP', ['fin-service']], ['WMS', ['wms-stock']],
    ])
    expect(m.columns.every((c) => !c.offCatalog && !c.fromScenario)).toBe(true)
    expect(m.rows.map((r) => [r.key, r.display, r.fromScenario])).toEqual([
      ['maker', '', false], ['auditor', '', false], ['keeper', '', false],
    ])
    const maker = m.rows[0].cells
    expect(maker[0].parts).toEqual([{
      service: 'crm-order', unknown: false,
      lines: [{ key: 'maker', identity: 'crm-a', state: 'direct' }],
    }])
    expect(maker[1].parts[0].lines).toEqual([{ key: 'maker', identity: 'erp-a2', state: 'overridden' }])
    expect(maker[2].parts[0].lines).toEqual([])                          // 制单人在 WMS 没有映射
    expect(m.rows[1].cells[1].parts[0].lines).toEqual([{ key: 'auditor', identity: 'erp-b', state: 'inherited' }])
    expect(m.columns.every((c) => !c.broken && c.unknown.length === 0)).toBe(true)
    // 没验证场景:格上没有场景层;映射数 = 生效的对数
    expect(m.validated).toBe(false)
    expect(m.rows[0].cells[0].uses).toBeNull()
    expect(m.mappedCount).toBe(4)
    expect(m.usedCount).toBe(0)
    expect(m.gaps).toEqual([])
  })

  it('同一系统的多个基础服务落在同一列:格内每个基础服务一行', () => {
    const m = buildMatrix(matrixSourceOf([
      { service: 'fin-service', direct: { maker: 'erp-a' }, ref: off },
      { service: 'fin-stock', direct: { maker: 'erp-s', keeper: 'erp-k' }, ref: off },
    ], [], 'ready'), SYSTEM_OF)
    expect(m.columns.map((c) => [c.key, c.services])).toEqual([['ERP', ['fin-service', 'fin-stock']]])
    expect(m.rows.map((r) => r.key)).toEqual(['maker', 'keeper'])
    expect(m.rows[0].cells[0].parts.map((p) => [p.service, p.lines])).toEqual([
      ['fin-service', [{ key: 'maker', identity: 'erp-a', state: 'direct' }]],
      ['fin-stock', [{ key: 'maker', identity: 'erp-s', state: 'direct' }]],
    ])
  })

  it('不在主档的服务自成一组并标出;引用条目的问题随列带出', () => {
    const m = buildMatrix(matrixSourceOf([
      { service: 'legacy-thing', direct: { ops: 'legacy-a' }, ref: off },
    ], [], 'ready'), SYSTEM_OF)
    expect(m.columns).toHaveLength(1)
    expect(m.columns[0].key).toBe('legacy-thing')
    expect(m.columns[0].name).toBe('legacy-thing')
    expect(m.columns[0].offCatalog).toBe(true)
  })

  it('列随映射层带上「引用有问题」与「继承待定」:前者指得回去改,后者等清单', () => {
    const broken = buildMatrix(matrixSourceOf([
      ENTRIES[0],
      { service: 'fin-service', direct: {}, ref: { on: true, comboId: 9, overrides: {} } },
    ], [COMBO], 'ready'), SYSTEM_OF)
    expect(broken.columns.map((c) => c.broken)).toEqual([false, true])

    const waiting = buildMatrix(matrixSourceOf([
      ENTRIES[0],
      { service: 'fin-service', direct: {}, ref: { on: true, comboId: 7, overrides: {} } },
    ], [], 'loading'), SYSTEM_OF)
    expect(waiting.columns.map((c) => c.broken)).toEqual([false, false])
    expect(waiting.columns[1].unknown).toEqual(['fin-service'])
    // 继承的映射待定:那一格不出行(只有 CRM 的直接映射成了行)
    expect(waiting.rows.map((r) => r.key)).toEqual(['maker'])
    expect(waiting.rows[0].cells[1].parts).toEqual([{ service: 'fin-service', lines: [], unknown: true }])
  })

  it('没有任何服务条目:空表', () => {
    const m = buildMatrix(matrixSourceOf([], [], 'ready'), SYSTEM_OF)
    expect(m.columns).toEqual([])
    expect(m.rows).toEqual([])
    expect(m.mappedCount).toBe(0)
  })
})

describe('applyScenario —— 验证场景:每格 无需使用 / 已匹配 / 待匹配', () => {
  function row(over: Partial<PreviewParticipant> & Pick<PreviewParticipant, 'key' | 'service'>): PreviewParticipant {
    return {
      display: over.key, label: `p-${over.key}-${over.service}`, identity: 'x', steps: [1], hooks: [],
      source: 'exec_config', account: null, ...over,
    }
  }

  it('场景用到的格:已匹配带账户与步骤;场景声明了该参与者但该系统没用 → 无需使用;没用到的行照旧', () => {
    const base = buildMatrix(matrixSourceOf(ENTRIES, [COMBO], 'ready'), SYSTEM_OF)
    const m = applyScenario(base, [
      row({ key: 'maker', display: '制单人', service: 'crm-order', identity: 'crm-a', steps: [1, 2], account: { id: 1, username: 'u_crm', envId: 1, isDefault: true } }),
      row({ key: 'maker', display: '制单人', service: 'fin-service-order', identity: 'erp-a2', steps: [3] }),   // 别名式服务键 → fin-service
    ], SYSTEM_OF, CATALOG)
    expect(m.validated).toBe(true)
    expect(m.rows[0].display).toBe('制单人')
    const cells = m.rows[0].cells
    expect(cells[0].uses).toEqual([{
      service: 'crm-order', kind: 'matched', identity: 'crm-a', steps: [1, 2], hooks: [],
      account: 'u_crm', draftMapped: true,
    }])
    expect(cells[1].uses).toEqual([{
      service: 'fin-service', kind: 'matched', identity: 'erp-a2', steps: [3], hooks: [],
      account: null, draftMapped: true,
    }])
    expect(cells[2].uses).toEqual([])                 // WMS:制单人在那里没有步骤 → 无需使用
    expect(m.rows[1].cells.every((c) => (c.uses ?? []).length === 0)).toBe(true)   // 审核人没被用到
    expect(m.usedCount).toBe(2)
    expect(m.gapCount).toBe(0)
    // 底表没被改(宿主每次按草稿现算;函数自己也不动传进来的表)
    expect(base.validated).toBe(false)
    expect(base.rows[0].cells[0].uses).toBeNull()
  })

  it('缺口:identity 为空 → 待匹配,带步骤与原因;场景用到的参与者和系统补进行列', () => {
    // 底表只有 CRM:ERP、WMS 与 仓管员、审核人 都是场景带进来的,草稿里没有映射
    const m = applyScenario(buildMatrix(matrixSourceOf([ENTRIES[0]], [COMBO], 'ready'), SYSTEM_OF), [
      row({ key: 'maker', display: '制单人', service: 'crm-order', identity: 'crm-a' }),
      row({ key: 'keeper', display: '仓管员', service: 'wms-stock', identity: null, steps: [5] }),
      row({ key: 'auditor', display: '审核人', service: 'fin-service', identity: null, reason: 'override_orphaned', steps: [4] }),
    ], SYSTEM_OF, CATALOG)
    // 补出来的列按场景里首次出现的顺序排在配置的列之后
    expect(m.columns.map((c) => [c.key, c.fromScenario])).toEqual([
      ['CRM', false], ['WMS', true], ['ERP', true],
    ])
    expect(m.gapCount).toBe(2)
    expect(m.gaps.map((g) => [g.key, g.display, g.service, g.use.kind, g.use.draftMapped])).toEqual([
      ['keeper', '仓管员', 'wms-stock', 'gap', false],
      ['auditor', '审核人', 'fin-service', 'gap', false],
    ])
    expect(m.gaps[0].use.steps).toEqual([5])
    expect(m.gaps[1].use.reason).toBe('override_orphaned')
    expect(m.gaps.map((g) => [g.row, g.column])).toEqual([[1, 1], [2, 2]])   // 行列坐标
  })

  it('场景用到、配置里没有的系统 → 补成一列(标 fromScenario);参与者 → 补成一行(带显示名)', () => {
    const m = applyScenario(buildMatrix(matrixSourceOf([ENTRIES[0]], [COMBO], 'ready'), SYSTEM_OF), [
      row({ key: 'maker', display: '制单人', service: 'crm-order', identity: 'crm-a' }),
      row({ key: 'keeper', display: '仓管员', service: 'wms-stock', identity: null, steps: [5] }),
    ], SYSTEM_OF, CATALOG)
    expect(m.columns.map((c) => [c.key, c.fromScenario])).toEqual([['CRM', false], ['WMS', true]])
    expect(m.rows.map((r) => [r.key, r.display, r.fromScenario])).toEqual([
      ['maker', '制单人', false], ['keeper', '仓管员', true],
    ])
    expect(m.rows[1].cells[0].uses).toEqual([])        // 仓管员在 CRM 无需使用
    expect(m.rows[1].cells[1].uses?.[0]).toMatchObject({ kind: 'gap', steps: [5] })
  })

  it('草稿里已经配了、库里的还没有的缺口:draftMapped = true(映射行照旧显示,场景层标待匹配)', () => {
    const base = buildMatrix(matrixSourceOf(ENTRIES, [COMBO], 'ready'), SYSTEM_OF)
    const m = applyScenario(base, [
      row({ key: 'keeper', display: '仓管员', service: 'wms-stock', identity: null, steps: [5] }),
    ], SYSTEM_OF, CATALOG)
    expect(m.gaps[0].use.draftMapped).toBe(true)
    expect(m.rows.find((r) => r.key === 'keeper')!.cells[2].parts[0].lines).toEqual([
      { key: 'keeper', identity: 'wms-k', state: 'direct' },
    ])
  })

  it('场景把一个系统里配置没有的基础服务带进来:落进同一个系统列(列内多一个服务),格内多一行;底表不动', () => {
    const base = buildMatrix(matrixSourceOf([ENTRIES[1]], [COMBO], 'ready'), SYSTEM_OF)
    const m = applyScenario(base, [
      row({ key: 'auditor', display: '审核人', service: 'fin-stock', identity: null, steps: [6] }),
    ], SYSTEM_OF, CATALOG)
    expect(m.columns.map((c) => [c.key, c.services, c.fromScenario])).toEqual([
      ['ERP', ['fin-service', 'fin-stock'], false],
    ])
    expect(m.gaps.map((g) => g.service)).toEqual(['fin-stock'])
    const cell = m.rows[1].cells[0]                         // 审核人 × ERP
    expect(cell.parts.map((p) => p.service)).toEqual(['fin-service'])   // 段 = 草稿里的基础服务
    expect(cell.parts[0].lines).toEqual([{ key: 'auditor', identity: 'erp-b', state: 'inherited' }])
    // 审核人在 fin-service 上有继承的映射,缺口却在 fin-stock 上 → 不算「草稿里已配」
    expect(cell.uses?.[0]).toMatchObject({ service: 'fin-stock', kind: 'gap', draftMapped: false })
    expect(base.validated).toBe(false)
    expect(base.columns[0].services).toEqual(['fin-service'])
    expect(base.rows.map((r) => r.key)).toEqual(['maker', 'auditor'])
    expect(base.rows[1].cells[0].uses).toBeNull()
  })

  it('失效的覆盖不算「草稿里已配」:运行时这一格落缺口,保存也补不上', () => {
    const base = buildMatrix(matrixSourceOf([{
      service: 'fin-service', direct: {},
      ref: { on: true, comboId: 7, overrides: { maker: 'erp-a2', ghost: 'erp-x' } },
    }], [COMBO], 'ready'), SYSTEM_OF)
    const m = applyScenario(base, [
      row({ key: 'ghost', display: '幽灵', service: 'fin-service', identity: null, reason: 'override_orphaned', steps: [7] }),
    ], SYSTEM_OF, CATALOG)
    expect(m.gaps[0].use.draftMapped).toBe(false)
    expect(m.rows[2].cells[0].parts[0].lines).toEqual([    // 幽灵这一行:失效的覆盖照列出来
      { key: 'ghost', identity: 'erp-x', state: 'orphaned' },
    ])
  })

  it('同一参与者在同一系统的两个基础服务上被用到:一格两条;重复行只算一项', () => {
    const base = buildMatrix(matrixSourceOf([
      { service: 'fin-service', direct: { maker: 'erp-a' }, ref: off },
      { service: 'fin-stock', direct: { maker: 'erp-s' }, ref: off },
    ], [], 'ready'), SYSTEM_OF)
    const m = applyScenario(base, [
      row({ key: 'maker', display: '制单人', service: 'fin-service', identity: 'erp-a', steps: [1] }),
      row({ key: 'maker', display: '制单人', service: 'fin-stock', identity: 'erp-s', steps: [2] }),
      row({ key: 'maker', display: '制单人', service: 'fin-service', identity: 'erp-a', steps: [1] }),
    ], SYSTEM_OF, CATALOG)
    expect(m.usedCount).toBe(2)
    expect(m.rows[0].cells[0].uses?.map((u) => [u.service, ...u.steps])).toEqual([
      ['fin-service', 1], ['fin-stock', 2],
    ])
  })
})

describe('T04(需求稿 §2.1):订单全流程的矩阵只报 WMS 缺项', () => {
  function p(key: string, display: string, service: string, identity: string | null, steps: number[]): PreviewParticipant {
    return {
      key, display, service, label: `p-${key}-${service}`, identity, steps, hooks: [],
      source: identity ? 'exec_config' : null, account: identity ? { id: 1, username: `u_${identity}`, envId: 1, isDefault: true } : null,
    }
  }
  const FLOW: PreviewParticipant[] = [
    p('maker', '制单人', 'crm-order', 'crm_a', [1]),
    p('maker', '制单人', 'fin-service', 'erp_a', [2]),
    p('seller2', '另一位销售员', 'fin-service', 'erp_b', [3]),
    p('auditor', '审核人', 'fin-service', 'erp_mgr', [4]),
    p('keeper', '仓管员', 'wms-stock', null, [5]),           // 出库步骤:缺
  ]
  const CFG: MatrixEntryInput[] = [
    { service: 'crm-order', direct: { maker: 'crm_a' }, ref: off },
    { service: 'fin-service', direct: { maker: 'erp_a', seller2: 'erp_b', auditor: 'erp_mgr' }, ref: off },
  ]

  it('只报仓管员 × WMS 一处,定位到出库步骤;其余按原型落成 已匹配 / 无需使用;使用 5 项', () => {
    const m = applyScenario(buildMatrix(matrixSourceOf(CFG, [], 'ready'), SYSTEM_OF), FLOW, SYSTEM_OF, CATALOG)
    expect(m.columns.map((c) => c.key)).toEqual(['CRM', 'ERP', 'WMS'])
    expect(m.gaps).toHaveLength(1)
    expect(m.gaps[0]).toMatchObject({ key: 'keeper', display: '仓管员', service: 'wms-stock' })
    expect(m.gaps[0].use.steps).toEqual([5])
    expect(m.usedCount).toBe(5)
    // 原型那张表:制单人 CRM ✓ / ERP ✓ / WMS 无需使用 …
    const cell = (key: string, col: string) => {
      const r = m.rows.find((x) => x.key === key)!
      return r.cells[m.columns.find((c) => c.key === col)!.index].uses!
    }
    expect(cell('maker', 'CRM')).toEqual([expect.objectContaining({ kind: 'matched', identity: 'crm_a', account: 'u_crm_a' })])
    expect(cell('maker', 'ERP')[0]).toMatchObject({ kind: 'matched', identity: 'erp_a' })
    expect(cell('maker', 'WMS')).toEqual([])
    expect(cell('seller2', 'CRM')).toEqual([])
    expect(cell('seller2', 'ERP')[0]).toMatchObject({ kind: 'matched', identity: 'erp_b' })
    expect(cell('seller2', 'WMS')).toEqual([])
    expect(cell('auditor', 'ERP')[0]).toMatchObject({ kind: 'matched', identity: 'erp_mgr' })
    expect(cell('keeper', 'CRM')).toEqual([])
    expect(cell('keeper', 'ERP')).toEqual([])
    expect(cell('keeper', 'WMS')[0]).toMatchObject({ kind: 'gap', draftMapped: false })
  })

  it('补齐(WMS 映射加上)再验证:缺口消失', () => {
    const flow = FLOW.map((r) => r.key === 'keeper'
      ? { ...r, identity: 'wms_k', source: 'exec_config' as const } : r)
    const cfg = [...CFG, { service: 'wms-stock', direct: { keeper: 'wms_k' }, ref: off }]
    const m = applyScenario(buildMatrix(matrixSourceOf(cfg, [], 'ready'), SYSTEM_OF), flow, SYSTEM_OF, CATALOG)
    expect(m.gapCount).toBe(0)
    expect(m.mappedCount).toBe(5)
  })
})

describe('foldInitial —— 窄屏的初值', () => {
  it('视口宽度拿得到且窄于 48rem(768px)→ 折叠;拿不到 / 够宽 → 表', () => {
    expect(foldInitial(375)).toBe(true)
    expect(foldInitial(767)).toBe(true)
    expect(foldInitial(768)).toBe(false)
    expect(foldInitial(1440)).toBe(false)
    expect(foldInitial(null)).toBe(false)
  })
})
