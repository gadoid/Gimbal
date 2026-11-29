import { describe, expect, it } from 'vitest'
import {
  CarryCsvError, buildBoundCsv, buildCarryTemplate, buildDefaultsCsv,
  buildDefaultsTemplateCsv, mergeCarryCsv, mergeDefaultsCsv, parseCarryCsv,
} from '../carry-csv'
import type { DefaultCarryRow } from '../carry-csv'
import type { ServiceCarryRow } from '../carry-entries'

/** 标准形态:三列、path 在首列、LF、无 BOM(存量三列格式照旧)。 */
const STD = 'path,value,is_null\n$.remark,对公备注,0\n$.action,,1\n$.notes,,0\n'

describe('parseCarryCsv — 解析(表头按名定位 + RFC4180)', () => {
  it('标准形态:is_null 1→true、0→true 之外按 false;空 value 保留空串', () => {
    const rows = parseCarryCsv(STD)
    expect(rows).toEqual([
      { path: '$.remark', value: '对公备注', isNull: false, removed: false },
      { path: '$.action', value: '', isNull: true, removed: false },
      { path: '$.notes', value: '', isNull: false, removed: false },
    ])
  })

  it('表头按名定位:path 不在第一列(Excel 调过列序)也能解析', () => {
    const rows = parseCarryCsv('is_null,path,value\n0,$.remark,qa 备注\n')
    expect(rows).toEqual([{ path: '$.remark', value: 'qa 备注', isNull: false, removed: false }])
  })

  it('Excel 导出形态:UTF-8 BOM + CRLF 兼容', () => {
    const rows = parseCarryCsv('﻿path,value,is_null\r\n$.remark,r1,0\r\n')
    expect(rows).toEqual([{ path: '$.remark', value: 'r1', isNull: false, removed: false }])
  })

  it('表头列名两侧空白容忍,数据 path 亦 trim;value 不 trim(空格是值的一部分)', () => {
    const rows = parseCarryCsv(' path , value , is_null \n $.remark ,  v ,0\n')
    expect(rows).toEqual([{ path: '$.remark', value: '  v ', isNull: false, removed: false }])
  })

  it('RFC4180:引号字段内嵌换行 + 转义双引号("")→(")', () => {
    const rows = parseCarryCsv(
      'path,value,is_null\n"$.remark","多行\n值""引号""",0\n',
    )
    expect(rows).toEqual([
      { path: '$.remark', value: '多行\n值"引号"', isNull: false, removed: false },
    ])
  })

  it('RFC4180:引号内逗号不断列,value 含逗号原样保留', () => {
    const rows = parseCarryCsv('path,value,is_null\n$.remark,"a,b",0\n')
    expect(rows).toEqual([{ path: '$.remark', value: 'a,b', isNull: false, removed: false }])
  })

  it('可选 removed 列(计划切片 5):=1 墓碑行,value/is_null 忽略', () => {
    const rows = parseCarryCsv(
      'path,value,is_null,removed\n$.remark,v,0,\n$.gone,x,1,\n$.gone2,,0,1\n',
    )
    expect(rows).toEqual([
      { path: '$.remark', value: 'v', isNull: false, removed: false },
      { path: '$.gone', value: 'x', isNull: true, removed: false },
      { path: '$.gone2', value: '', isNull: false, removed: true },
    ])
  })

  it('removed 非法(非 0/1/空)→ 报行号拒绝', () => {
    expect(() =>
      parseCarryCsv('path,value,is_null,removed\n$.remark,a,0,yes\n'),
    ).toThrow(/1/)
  })

  it('缺列整单拒绝:报出缺的列名', () => {
    expect(() => parseCarryCsv('path,value\n$.remark,x\n')).toThrow(CarryCsvError)
    expect(() => parseCarryCsv('path,value\n$.remark,x\n')).toThrow(/is_null/)
  })

  it('未知列整单拒绝:报出多余列名(removed 之外不容错列)', () => {
    expect(() => parseCarryCsv('path,value,is_null,extra\n$.remark,x,0,y\n'))
      .toThrow(/extra/)
  })

  it('CSV 内重复 path 整单拒绝(R1-M2:dict 键折叠会静默覆盖)', () => {
    expect(() => parseCarryCsv('path,value,is_null\n$.remark,a,0\n$.remark,b,0\n'))
      .toThrow(/\$\.remark/)
  })

  it('非法 is_null(非 0/1/空)→ 报行号拒绝', () => {
    expect(() => parseCarryCsv('path,value,is_null\n$.remark,a,0\n$.notes,b,yes\n'))
      .toThrow(/2/)
  })

  it('空 path 数据行 → 报行号拒绝', () => {
    expect(() => parseCarryCsv('path,value,is_null\n,a,0\n')).toThrow(/1/)
  })

  it('字段数与表头不齐 → 报行号拒绝', () => {
    expect(() => parseCarryCsv('path,value,is_null\n$.remark\n')).toThrow(/1/)
  })

  it('尾随空行/空内容行跳过,不视为数据', () => {
    const rows = parseCarryCsv('path,value,is_null\n$.remark,a,0\n\n\n')
    expect(rows).toEqual([{ path: '$.remark', value: 'a', isNull: false, removed: false }])
  })

  it('模板安全规则:value 空 + is_null 空 → 该行不导入(未填 = 无操作)', () => {
    const rows = parseCarryCsv('path,value,is_null\n$.remark,,\n$.notes,n1,\n$.action,,0\n')
    // $.remark 两空 → 丢弃;$.notes 只填 value → 导入;$.action 显式 0 + 空 value → 空串
    expect(rows).toEqual([
      { path: '$.notes', value: 'n1', isNull: false, removed: false },
      { path: '$.action', value: '', isNull: false, removed: false },
    ])
  })

  it('墓碑行不受两空安全规则影响:removed=1 两空也导入', () => {
    const rows = parseCarryCsv('path,value,is_null,removed\n$.gone,,,1\n')
    expect(rows).toEqual([{ path: '$.gone', value: '', isNull: false, removed: true }])
  })
})

describe('buildCarryTemplate — 字段面 → 模板 CSV', () => {
  const FACE = (): ServiceCarryRow[] => [
    { path: '$.remark', type: 'string', value: '已有值', isNull: false, isRemoved: false, hasRow: true },
    { path: '$.action', type: 'string', value: '', isNull: true, isRemoved: false, hasRow: true },
    { path: '$.notes', type: 'string', value: '', isNull: false, isRemoved: false, hasRow: true }, // 显式空串绑定
    { path: '$.gone', type: 'string', value: '', isNull: false, isRemoved: true, hasRow: true }, // 墓碑
    { path: '$.cancel_remark', type: 'string', value: '', isNull: false, isRemoved: false, hasRow: false }, // 未绑定
  ]

  it('面全量 path 入模板:值行带值/null=1/空串=0,墓碑 removed=1,未绑定两空', () => {
    expect(buildCarryTemplate(FACE())).toBe(
      'path,value,is_null,removed\n'
      + '$.remark,已有值,,\n'
      + '$.action,,1,\n'
      + '$.notes,,0,\n'
      + '$.gone,,,1\n'
      + '$.cancel_remark,,,\n',
    )
  })

  it('值含逗号/引号/换行时 RFC4180 转义', () => {
    const rows: ServiceCarryRow[] = [
      { path: '$.remark', type: 'string', value: 'a,b\n"c"', isNull: false, isRemoved: false, hasRow: true },
    ]
    expect(buildCarryTemplate(rows)).toBe(
      'path,value,is_null,removed\n$.remark,"a,b\n""c""",,\n',
    )
  })

  it('round-trip:模板导出 → 再导入 = 绑定态不变(墓碑/未绑定行保持)', () => {
    const face = FACE()
    const reParsed = parseCarryCsv(buildCarryTemplate(face))
    const target = FACE().map((r) => ({ ...r, value: '', isNull: false, isRemoved: false, hasRow: false }))
    mergeCarryCsv(target, reParsed)
    expect(target).toEqual(face)
  })
})

describe('mergeCarryCsv — 合并进字段面行', () => {
  /** 页面现场:面两行,一行已有绑定,一行全新。 */
  const FACE = (): ServiceCarryRow[] => [
    { path: '$.remark', type: 'string', value: '旧值', isNull: false, isRemoved: false, hasRow: true },
    { path: '$.notes', type: 'string', value: '', isNull: false, isRemoved: false, hasRow: false },
  ]

  it('命中行:值覆盖;无行导入值 = 建行(hasRow=true,对齐 B1 语义)', () => {
    const rows = FACE()
    const report = mergeCarryCsv(rows, [
      { path: '$.remark', value: '新值', isNull: false, removed: false },
      { path: '$.notes', value: 'n1', isNull: false, removed: false },
    ])
    expect(rows[0]).toEqual({ path: '$.remark', type: 'string', value: '新值', isNull: false, isRemoved: false, hasRow: true })
    expect(rows[1]).toEqual({ path: '$.notes', type: 'string', value: 'n1', isNull: false, isRemoved: false, hasRow: true })
    expect(report.applied).toBe(2)
    expect(report.skippedUnknown).toEqual([])
  })

  it('is_null=1 行:isNull=true 且 value 清空(对齐 toggleNull:设 null 隐含建行)', () => {
    const rows = FACE()
    mergeCarryCsv(rows, [{ path: '$.remark', value: '将被忽略', isNull: true, removed: false }])
    expect(rows[0]).toEqual({ path: '$.remark', type: 'string', value: '', isNull: true, isRemoved: false, hasRow: true })
  })

  it('removed=1 行:isRemoved=true(墓碑态),is_null/值复位', () => {
    const rows = FACE()
    mergeCarryCsv(rows, [{ path: '$.remark', value: '忽略', isNull: true, removed: true }])
    expect(rows[0]).toEqual({ path: '$.remark', type: 'string', value: '', isNull: false, isRemoved: true, hasRow: true })
  })

  it('面外 path:进 skippedUnknown 报告,行不动(契约门控会滤掉)', () => {
    const rows = FACE()
    const report = mergeCarryCsv(rows, [
      { path: '$.ghost', value: 'x', isNull: false, removed: false },
      { path: '$.remark', value: 'ok', isNull: false, removed: false },
    ])
    expect(report.applied).toBe(1)
    expect(report.skippedUnknown).toEqual(['$.ghost'])
    expect(rows[0].value).toBe('ok')
    // 面外行不会凭空造行
    expect(rows.some((r) => r.path === '$.ghost')).toBe(false)
  })
})

describe('buildBoundCsv — 服务绑定导出(仅已绑定行)', () => {
  const FACE = (): ServiceCarryRow[] => [
    { path: '$.remark', type: 'string', value: '绑定值', isNull: false, isRemoved: false, hasRow: true },
    { path: '$.action', type: 'string', value: '', isNull: true, isRemoved: false, hasRow: true },
    { path: '$.notes', type: 'string', value: '', isNull: false, isRemoved: false, hasRow: true }, // 显式空串
    { path: '$.gone', type: 'string', value: '', isNull: false, isRemoved: true, hasRow: true }, // 墓碑
    { path: '$.cancel_remark', type: 'string', value: '', isNull: false, isRemoved: false, hasRow: false }, // 未绑定
  ]

  it('只导出 hasRow 行:null=1、显式空串=0、墓碑 removed=1,未绑定不进文件', () => {
    expect(buildBoundCsv(FACE())).toBe(
      'path,value,is_null,removed\n'
      + '$.remark,绑定值,,\n'
      + '$.action,,1,\n'
      + '$.notes,,0,\n'
      + '$.gone,,,1\n',
    )
  })

  it('无绑定行 = 纯表头(调用方据此禁用按钮)', () => {
    const none = FACE().map((r) => ({ ...r, hasRow: false }))
    expect(buildBoundCsv(none)).toBe('path,value,is_null,removed\n')
  })

  it('round-trip:导出 → 导回全 face = 未绑定行不动,绑定/墓碑行原样恢复', () => {
    const face = FACE()
    const reParsed = parseCarryCsv(buildBoundCsv(face))
    const target = FACE().map((r) => ({ ...r, value: '', isNull: false, isRemoved: false, hasRow: false }))
    mergeCarryCsv(target, reParsed)
    expect(target).toEqual(face)
  })
})

describe('buildDefaultsCsv / buildDefaultsTemplateCsv — 全局默认导出与模板', () => {
  const ROWS = (): DefaultCarryRow[] => [
    { path: '$.headers.X-Trace-Id', value: 'trace-1', isNull: false },
    { path: '$.remark', value: '', isNull: true },        // null 默认
    { path: '$.notes', value: '', isNull: false },        // 显式空串默认
    { path: '', value: '', isNull: false },               // 空白新行
  ]

  it('编码:null=1、显式空串=0、常规值空 is_null;空白 path 行跳过', () => {
    expect(buildDefaultsCsv(ROWS())).toBe(
      'path,value,is_null\n'
      + '$.headers.X-Trace-Id,trace-1,\n'
      + '$.remark,,1\n'
      + '$.notes,,0\n',
    )
  })

  it('值含逗号/引号/换行时 RFC4180 转义', () => {
    const rows: DefaultCarryRow[] = [{ path: '$.remark', value: 'a,b\n"c"', isNull: false }]
    expect(buildDefaultsCsv(rows)).toBe('path,value,is_null\n$.remark,"a,b\n""c""",\n')
  })

  it('模板 = 表头 + 一行两空示例:解析后被安全规则丢弃,原样导回无操作', () => {
    expect(buildDefaultsTemplateCsv()).toBe('path,value,is_null\n$.headers.X-Trace-Id,,\n')
    expect(parseCarryCsv(buildDefaultsTemplateCsv())).toEqual([])
  })

  it('round-trip:导出 → 清空表 → 导回 = 原默认态恢复', () => {
    const rows = ROWS()
    const reParsed = parseCarryCsv(buildDefaultsCsv(rows))
    const target: DefaultCarryRow[] = []
    mergeDefaultsCsv(target, reParsed)
    expect(target).toEqual(rows.filter((r) => r.path))
  })
})

describe('mergeDefaultsCsv — 全局默认导入 upsert(无 face 门控)', () => {
  const ROWS = (): DefaultCarryRow[] => [
    { path: '$.remark', value: '旧值', isNull: false },
    { path: '', value: '', isNull: false }, // 空白新行:不参与匹配
  ]

  it('已有 path 更新值,新 path 追加行;空白表内行不被撞', () => {
    const rows = ROWS()
    const report = mergeDefaultsCsv(rows, [
      { path: '$.remark', value: '新值', isNull: false, removed: false },
      { path: '$.headers.X-Trace-Id', value: 'trace-9', isNull: false, removed: false },
    ])
    expect(report).toEqual({ updated: 1, added: 1 })
    expect(rows).toEqual([
      { path: '$.remark', value: '新值', isNull: false },
      { path: '', value: '', isNull: false },
      { path: '$.headers.X-Trace-Id', value: 'trace-9', isNull: false },
    ])
  })

  it('is_null=1 行:isNull=true 且值清空(对齐表格「设 null」交互)', () => {
    const rows = ROWS()
    mergeDefaultsCsv(rows, [{ path: '$.remark', value: '将被忽略', isNull: true, removed: false }])
    expect(rows[0]).toEqual({ path: '$.remark', value: '', isNull: true })
  })

  it('同份 CSV 导两遍 = 幂等(第二遍全落 updated,行数不增)', () => {
    const rows: DefaultCarryRow[] = []
    const parsed = parseCarryCsv('path,value,is_null\n$.remark,r1,\n$.notes,,1\n')
    mergeDefaultsCsv(rows, parsed)
    const again = mergeDefaultsCsv(rows, parsed)
    expect(again).toEqual({ updated: 2, added: 0 })
    expect(rows).toHaveLength(2)
  })
})
