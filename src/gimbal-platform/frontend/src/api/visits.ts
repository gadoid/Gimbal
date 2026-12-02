/**
 * api/visits.ts — 本人最近访问(DP-03 轻量版,2026-12-02)。
 *
 * 写点 = App.vue 路由 watch 的项目分支(kind=project,60s 同对象去抖,
 * fire-and-forget —— 失败静默:记录是统计不是错误)。读面留待切换器
 * 「最近访问」分组(P2)与工作台卡片消费;其余 kind 的写点随各自
 * 消费页接入,API 现成。
 */
import http from '@/api/http'

export type VisitKind =
  | 'scenario' | 'suite' | 'project' | 'execution' | 'integration_task'

export interface VisitRecordIn {
  kind: VisitKind
  objectId: string
}

export interface RecentVisitItem {
  kind: VisitKind
  objectId: string
  title: string
  projectId: number | null
  visitedAt: string
  visitCount: number
}

export function recordVisit(payload: VisitRecordIn): Promise<RecentVisitItem> {
  return http.post<RecentVisitItem>('/me/visits', payload).then((r) => r.data)
}

export function listRecentVisits(
  params: { kind?: VisitKind; limit?: number } = {},
): Promise<RecentVisitItem[]> {
  return http.get<RecentVisitItem[]>('/me/recent-visits', { params })
    .then((r) => r.data)
}
