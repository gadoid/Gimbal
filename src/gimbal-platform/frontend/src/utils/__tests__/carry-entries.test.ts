import { describe, expect, it } from 'vitest'
import { buildServiceEntries, parseRowValue, rowTextOf } from '../carry-entries'

/** 首次配置核心场景:面有字段、绑定表全空(全部 hasRow=false)。 */
const FRESH_FACE = [
  { path: '$.remark', type: 'string', value: '', isNull: false, isRemoved: false, hasRow: false },
  { path: '$.trace_id', type: 'string', value: '', isNull: false, isRemoved: false, hasRow: false },
]

describe('buildServiceEntries — 行四态 → union 条目编码(计划切片 5)', () => {
  it('无行无输入 → 跳过(不注入,回退更粗层)', () => {
    expect(buildServiceEntries(FRESH_FACE)).toEqual({ entries: {}, invalid: [] })
  })

  it('B1 回归:无行但用户填了值 → 建行(旧编码 !hasRow→continue 会静默丢弃)', () => {
    const rows = [{ ...FRESH_FACE[0], value: 'qa-env-remark' }, FRESH_FACE[1]]
    expect(buildServiceEntries(rows)).toEqual({
      entries: { '$.remark': { value: 'qa-env-remark' } },
      invalid: [],
    })
  })

  it('无行 + isNull → 建行且 {"value": null}(设 null 隐含建行;显式 JSON null)', () => {
    const rows = [{ ...FRESH_FACE[0], isNull: true }, FRESH_FACE[1]]
    expect(buildServiceEntries(rows)).toEqual({
      entries: { '$.remark': { value: null } },
      invalid: [],
    })
  })

  it("hasRow 行清空输入 → 仍存空串值('' 是合法值,不是删行)", () => {
    const rows = [{ path: '$.remark', type: 'string', value: '', isNull: false, isRemoved: false, hasRow: true }]
    expect(buildServiceEntries(rows)).toEqual({
      entries: { '$.remark': { value: '' } },
      invalid: [],
    })
  })

  it('hasRow + isNull → 存显式 null({"value": null};绑定层屏蔽更粗层)', () => {
    const rows = [{ path: '$.remark', type: 'string', value: '', isNull: true, isRemoved: false, hasRow: true }]
    expect(buildServiceEntries(rows)).toEqual({
      entries: { '$.remark': { value: null } },
      invalid: [],
    })
  })

  it('墓碑行 → {"removed": true}(删除此坐标,细粒度层仍可重新定义)', () => {
    const rows = [{ path: '$.gone', type: 'string', value: '', isNull: false, isRemoved: true, hasRow: true }]
    expect(buildServiceEntries(rows)).toEqual({
      entries: { '$.gone': { removed: true } },
      invalid: [],
    })
  })

  it('清行(hasRow 清)→ 跳过 = 整表替换删除该坐标,更粗层透出', () => {
    const rows = [
      { path: '$.remark', type: 'string', value: '', isNull: false, isRemoved: false, hasRow: false },
      { path: '$.trace_id', type: 'string', value: 't-1', isNull: false, isRemoved: false, hasRow: true },
    ]
    expect(buildServiceEntries(rows)).toEqual({
      entries: { '$.trace_id': { value: 't-1' } },
      invalid: [],
    })
  })

  it('混合批次一次过:对象/数组按 type JSON 解析;integer 字面量化', () => {
    const rows = [
      ...FRESH_FACE,
      { path: '$.cfg', type: 'object', value: '{"a":1}', isNull: false, isRemoved: false, hasRow: false },
      { path: '$.ids', type: 'array', value: '[1,2]', isNull: false, isRemoved: false, hasRow: false },
      { path: '$.n', type: 'integer', value: '42', isNull: false, isRemoved: false, hasRow: false },
    ]
    expect(buildServiceEntries(rows)).toEqual({
      entries: {
        '$.cfg': { value: { a: 1 } },
        '$.ids': { value: [1, 2] },
        '$.n': { value: 42 },
      },
      invalid: [],
    })
  })

  it('object 行 JSON 非法 → invalid 报告(编辑页拦保存),不入 entries', () => {
    const rows = [
      { path: '$.cfg', type: 'object', value: '{oops', isNull: false, isRemoved: false, hasRow: true },
    ]
    expect(buildServiceEntries(rows)).toEqual({ entries: {}, invalid: ['$.cfg'] })
  })

  it('string type 数字输入保留字符串(契约 type 为准,宽松转换在后端)', () => {
    expect(parseRowValue('123', 'string')).toEqual({ ok: true, value: '123' })
    expect(parseRowValue('true', 'boolean')).toEqual({ ok: true, value: true })
    expect(parseRowValue('1.5', 'number')).toEqual({ ok: true, value: 1.5 })
    expect(parseRowValue('${var.x}', 'object')).toEqual({ ok: false })
  })

  it('rowTextOf 读解码:对象 JSON 文本、null/墓碑空串、标量 String', () => {
    expect(rowTextOf({ value: { a: [1] } })).toBe('{"a":[1]}')
    expect(rowTextOf({ value: null })).toBe('')
    expect(rowTextOf({ removed: true })).toBe('')
    expect(rowTextOf({ value: 42 })).toBe('42')
    expect(rowTextOf({ value: 'plain' })).toBe('plain')
  })
})
