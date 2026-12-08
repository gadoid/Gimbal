// trailQuery.ts — 授权变更流水的筛选 ↔ 地址栏(授权体系第 3 期)。
// 面板与后端说 snake_case(查询参数),地址栏说 camelCase(与路由其余部分
// 一致)。授权看板与用户详情页「项目与授权」页签共用,两处跳转落同一个地址。
import type { AuditLogFilters } from '@/api/admin'

export type TrailQuery = Record<string, string>

/** 筛选 → 地址栏参数。空值不带(跳转时下拉里没选的人不占位)。 */
export function trailFiltersToQuery(f: AuditLogFilters): TrailQuery {
  const q: TrailQuery = {}
  if (f.category) q.category = f.category
  if (f.action) q.action = f.action
  if (f.actor_id != null) q.actorId = String(f.actor_id)
  if (f.user_id != null) q.userId = String(f.user_id)
  if (f.project_id != null) q.projectId = String(f.project_id)
  if (f.since) q.since = f.since
  if (f.until) q.until = f.until
  return q
}

/** 地址栏参数 → 筛选。不是正整数的编号、认不出的类别一律当没有。 */
export function trailFiltersFromQuery(q: Record<string, unknown>): AuditLogFilters {
  const text = (v: unknown): string => (typeof v === 'string' ? v : '')
  const positive = (v: unknown): number | undefined => {
    const n = Number(text(v))
    return Number.isInteger(n) && n > 0 ? n : undefined
  }
  const f: AuditLogFilters = {}
  if (q.category === 'authz') f.category = 'authz'
  if (text(q.action)) f.action = text(q.action)
  const actor = positive(q.actorId)
  const user = positive(q.userId)
  const project = positive(q.projectId)
  if (actor != null) f.actor_id = actor
  if (user != null) f.user_id = user
  if (project != null) f.project_id = project
  if (text(q.since)) f.since = text(q.since)
  if (text(q.until)) f.until = text(q.until)
  return f
}
