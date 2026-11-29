/**
 * carry-entries.ts — CarryConfig 保存编码的纯核心(T15 fix R1;计划
 * 切片 5 union 化)。
 *
 * 行四态(hasRow/isNull/isRemoved/value — el-input 会把 null 折叠成 '',
 * 故 null/墓碑用布尔列承载)→ CarryValues(union 条目)的唯一编码点:
 * - 墓碑行(isRemoved)→ {"removed": true}:删除此坐标,更粗层不再
 *   透出,细粒度层仍可重新定义;
 * - 无行且无任何输入(值空、非 null、非墓碑)→ 跳过:不写入,运行时
 *   回退更粗层/继承层;
 * - 任何输入即建行:修复 B1 —— hasRow=false 的行输入框可编辑(透继承
 *   层 placeholder),旧编码 `!hasRow → continue` 把「无绑定行但用户
 *   填了值」的字段静默丢弃,PUT 后仍无该行却 toast 已保存;
 * - '' 是合法空串值:hasRow 行清空输入仍存 '';
 * - null 只能由 isNull 承载({"value": null},显式 JSON null);
 * - 非字符串值按契约 type 解析:object/array 走 JSON.parse(非法 →
 *   invalid 报告,保存被编辑页拦截);integer/number/boolean 尝试字面
 *   解析,未命中保留原串(后端宽松转换兜底)。
 *
 * 纯函数:单测不挂 Vue(模式同 carry-hint.ts)。
 */
import type { CarryJson, CarryValues } from '@/api/carry'

/** 服务绑定行编辑态(CarryConfig ServiceRow 的可编码子集)。type =
 * plate 声明契约类型(object/array/integer/number/boolean/string),
 * 供值列解析。 */
export interface ServiceCarryRow {
  path: string
  type: string
  value: string
  isNull: boolean
  isRemoved: boolean
  hasRow: boolean
}

/** 值解析:face type 驱动。object/array 严格 JSON(失败 = not ok);
 * 其余宽松(标量字面量优先,原文兜底 —— 存量字符串语义不破)。 */
export function parseRowValue(
  raw: string,
  type: string,
): { ok: true; value: CarryJson } | { ok: false } {
  const t = (type || 'string').toLowerCase()
  if (t === 'object' || t === 'array') {
    try {
      return { ok: true, value: JSON.parse(raw) as CarryJson }
    } catch {
      return { ok: false }
    }
  }
  if (raw === '') return { ok: true, value: '' }
  if (t === 'integer' || t === 'number') {
    const n = Number(raw)
    if (raw.trim() !== '' && Number.isFinite(n)) return { ok: true, value: n }
    return { ok: true, value: raw }
  }
  if (t === 'boolean') {
    if (raw === 'true') return { ok: true, value: true }
    if (raw === 'false') return { ok: true, value: false }
    return { ok: true, value: raw }
  }
  return { ok: true, value: raw }
}

export interface ServiceEntriesResult {
  entries: CarryValues
  /** object/array 行 JSON 非法的 path 清单(调用方拦保存并提示)。 */
  invalid: string[]
}

/** rows → union 条目:墓碑行优先;其次「无行且无输入」跳过(R1-B1);
 * isNull → {"value": null};其余按 face type 解析值。 */
export function buildServiceEntries(rows: readonly ServiceCarryRow[]): ServiceEntriesResult {
  const entries: CarryValues = {}
  const invalid: string[] = []
  for (const r of rows) {
    if (r.isRemoved) {
      entries[r.path] = { removed: true }
      continue
    }
    if (!r.hasRow && !r.value && !r.isNull) continue
    if (r.isNull) {
      entries[r.path] = { value: null }
      continue
    }
    const parsed = parseRowValue(r.value, r.type)
    if (!parsed.ok) {
      invalid.push(r.path)
      continue
    }
    entries[r.path] = { value: parsed.value }
  }
  return { entries, invalid }
}

/** 值表条目 → 行编辑值文本(读解码):字符串原样;对象/数组 JSON 文本;
 * 数字/布尔字面量;null/墓碑 → ''(null/墓碑态由布尔列承载)。 */
export function rowTextOf(
  entry: { value?: CarryJson; removed?: boolean } | undefined,
): string {
  if (!entry || ('removed' in entry && entry.removed)) return ''
  const v = (entry as { value: CarryJson }).value
  if (v === null || v === undefined) return ''
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}
