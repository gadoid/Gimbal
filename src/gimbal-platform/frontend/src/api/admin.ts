/**
 * api/admin.ts — admin 查询面(P2-3 审计日志;授权体系第 3 期起带流水筛选
 * 与导出,行为稿 §8.3 第 ④ 块)。
 */
import http from './http'

export interface AuditLogRow {
  id: number
  actorId: number | null
  actorName: string
  action: string
  resourceType: string | null
  resourceId: string | null
  detail: Record<string, unknown>
  createdAt: string
}

export interface AuditLogPage {
  items: AuditLogRow[]
  total: number
  page: number
  pageSize: number
  /** 可过滤的动作词表(筛选下拉用;后端 AUDIT_ACTIONS) */
  actions: string[]
  /** 授权变更类动作(授权看板的「授权变更流水」按它筛;后端
   *  AUTHZ_CHANGE_ACTIONS)。老后端不带 —— 缺位当空表 */
  authzActions?: string[]
}

/** 审计读面的筛选。键名即后端查询参数。 */
export interface AuditLogFilters {
  /** 动作名精确匹配 */
  action?: string
  /** 动作类别:authz = 授权变更类动作 */
  category?: 'authz'
  /** 操作者(用户 id) */
  actor_id?: number
  /** 受影响的人:资源列是这位用户,或 detail 里记着他,或是他负责的令牌 */
  user_id?: number
  /** 项目 id */
  project_id?: number
  /** 时间的下界 / 上界(ISO 8601,含) */
  since?: string
  until?: string
}

export function listAuditLogs(
  params?: AuditLogFilters & { page?: number; page_size?: number },
): Promise<AuditLogPage> {
  return http
    .get<AuditLogPage>('/admin/audit-logs', { params })
    .then((r) => r.data)
}

export interface AuditLogExport {
  /** CSV,后端已带 UTF-8 BOM(Excel 直接打开);原样落盘,不经文本解码 */
  blob: Blob
  /** 超过后端的导出上限(一万条),只导出了前面那些 */
  truncated: boolean
}

/** 导出筛选后的审计行;筛选参数与分页读面相同。 */
export function exportAuditLogs(params?: AuditLogFilters): Promise<AuditLogExport> {
  return http
    .get('/admin/audit-logs/export', { params, responseType: 'blob' })
    .then((r) => ({
      blob: r.data as Blob,
      truncated: String(r.headers['x-audit-truncated'] ?? '') === '1',
    }))
}
