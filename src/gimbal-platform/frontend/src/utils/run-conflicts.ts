import { scenarioSchemesUrl } from '@/utils/links'

// 只在初次定位时滚动，编辑网格时不抢走用户的滚动位置。
export const vLocateRow = {
  mounted(el: HTMLElement) {
    if (el.classList.contains('is-target')) el.scrollIntoView?.({ block: 'center' })
  },
}

export interface ConflictRow {
  datasetId: string
  rowIndex: number
  slot: string
}

export function conflictRows(detail?: Record<string, unknown>): ConflictRow[] {
  if (!Array.isArray(detail?.rows)) return []
  return detail.rows.filter((r): r is ConflictRow =>
    typeof r?.datasetId === 'string' && Number.isInteger(r.rowIndex) && r.rowIndex >= 0
    && typeof r.slot === 'string')
}

export function conflictUrl(scenario: string, scheme: string, row: ConflictRow) {
  return scenarioSchemesUrl(scenario, scheme) + '&' + new URLSearchParams({
    dataset: row.datasetId, row: String(row.rowIndex),
  })
}
