/**
 * notifications.ts — 通知中心 API(P1b/M2.5,权限方案 §3.3)。
 * 三接口 + 按 type 偏好 + 公告;铃铛 30s 轮询 unread-count。
 */
import http from './http'

export type Role = 'user' | 'admin' | 'super_admin'

export interface NotificationItem {
  id: number
  type: string
  title: string
  body: string
  link: string | null
  batchId: string | null
  createdAt: string
  readAt: string | null
}

export interface NotificationList {
  items: NotificationItem[]
  unread: number
  /** 后端 list 升级 page/pageSize/total 信封 */
  total: number
  page: number
  pageSize: number
}

export interface UnreadCount {
  count: number
  /** 角色版本(users.updated_at ISO):与本地快照不同 → refetch me */
  roleVersion: string | null
}

export type SwitchableType =
  | 'execution_finished'
  | 'adaptation_applied'
  | 'announcement'
  | 'scenario_unpublished'
  | 'role_changed'
  | 'resource_transferred'
  // 分发接收提醒(悬浮标签同一数据源;关 = 标签同步消失)。
  // resource_transferred(资源转让)= 所有权转移,留给离职处置线,语义不同。
  | 'resource_handoff'
  // 以下类型此前已在发射但没进开关清单 ——
  // 集成任务的高频告警(连续失败/自动暂停)此前用户无法关闭。
  | 'scenario.version_change'
  | 'integration'
  // 引用分享退场(ADR-0003 #20):一次性转换回执(历史 share_ref_* 行照常展示,
  // 标签保留在下方 LABELS)
  | 'share_ref_converted'
  // M2a S7.2:提升流程(加入申请审批)
  | 'project_promotion.pending'
  | 'project_promotion.approved'
  | 'project_promotion.rejected'
  // M2a S7.6:公共层 carry 改动被项目层覆盖遮住 → 项目管理员提醒
  | 'carry.shadowed'
  // M2b Q2:项目令牌负责人换绑 / 失格提醒
  | 'project_token'
  // 清理包 N(实现评审 E.5):以下 4 型后端早已发射、词表已登记,此前
  // 既进不了偏好开关也没有可读标签
  // 密码被管理员重置(本人收,连带说明个人令牌已失效)
  | 'account'
  // 项目删除撤权公示(成员的授权随删除流程被撤销)
  | 'project'
  // 维护者转移(新旧维护者都收)
  | 'maintenance_transferred'
  // 待适配(适配批次要改私有场景,属主自行适配)
  | 'adaptation_pending'
  // 私有空间与协作项目补全 · 切片 3:加入项目(授权相关,常开)—— 项目管理员收
  // 待审批与「有成员直接加入」,申请人收批准 / 驳回
  | 'project_join.pending'
  | 'project_join.approved'
  | 'project_join.rejected'
  | 'project_join.joined'
  // 授权体系切片 2e(D10):项目管理员添加成员、改成员角色、移除成员时通知
  // 当事人(授权相关,常开);自助退出与本人直接加入不发
  | 'project_member.added'
  | 'project_member.role_changed'
  | 'project_member.removed'

/** 授权类通知不可被本人关闭(议题 16):个人设置里只以「常开」提示展示,
 *  不出开关。真源 = 后端 services/notifications.py NOTIFICATION_ALWAYS_ON,
 *  对账见 __tests__/notificationsVocab.test.ts。 */
export const ALWAYS_ON_TYPES: readonly SwitchableType[] = [
  'role_changed',
  'project_promotion.pending',
  'project_promotion.approved',
  'project_promotion.rejected',
  'project_join.pending',
  'project_join.approved',
  'project_join.rejected',
  'project_join.joined',
  'project_member.added',
  'project_member.role_changed',
  'project_member.removed',
  'account',
  'project',
]

const ALL_TYPES: readonly SwitchableType[] = [
  'execution_finished',
  'adaptation_applied',
  'announcement',
  'scenario_unpublished',
  'role_changed',
  'resource_transferred',
  'resource_handoff',
  'scenario.version_change',
  'integration',
  'share_ref_converted',
  'project_promotion.pending',
  'project_promotion.approved',
  'project_promotion.rejected',
  'carry.shadowed',
  'project_token',
  'account',
  'project',
  'maintenance_transferred',
  'adaptation_pending',
  'project_join.pending',
  'project_join.approved',
  'project_join.rejected',
  'project_join.joined',
  'project_member.added',
  'project_member.role_changed',
  'project_member.removed',
]

/** 本人可关闭的类型 = 后端创建期词表 − 授权类(个人设置的通知开关逐项
 *  出开关;与后端的对账由 __tests__/notificationsVocab.test.ts 把守)。
 *  已退役的 share_ref_* 只在下方 LABELS 里留历史行的展示标签。 */
export const SWITCHABLE_TYPES: readonly SwitchableType[] =
  ALL_TYPES.filter((t) => !ALWAYS_ON_TYPES.includes(t))

export const NOTIFICATION_TYPE_LABELS: Record<string, string> = {
  execution_finished: '执行完成',
  adaptation_applied: '适配应用',
  announcement: '平台公告',
  scenario_unpublished: '场景下架',
  role_changed: '角色变更',
  resource_transferred: '资源转让',
  resource_handoff: '收到分享',
  'scenario.version_change': '场景版本变更',
  integration: '集成任务',
  'share_ref_received': '收到引用分享',
  'share_ref_revoked': '引用分享撤销',
  'share_ref_resource_deleted': '引用资源删除',
  'share_ref_owner_changed': '引用属主变更',
  'share_ref_converted': '引用转副本',
  'project_promotion.pending': '加入申请待审批',
  'project_promotion.approved': '加入申请已批准',
  'project_promotion.rejected': '加入申请被驳回',
  // 切片 3:加入项目(与上面「场景 / 场景集加入项目」的审批是两回事,文案分开)
  'project_join.pending': '加入项目申请待审批',
  'project_join.approved': '加入项目申请已批准',
  'project_join.rejected': '加入项目申请被驳回',
  'project_join.joined': '有成员加入项目',
  // 切片 2e:成员变更通知当事人(与管理员手动增删成员是同一回事的两端)
  'project_member.added': '被添加为项目成员',
  'project_member.role_changed': '项目角色变更',
  'project_member.removed': '被移出项目',
  'carry.shadowed': '公共层 carry 变更',
  project_token: '项目令牌',
  account: '密码被重置',
  project: '项目删除公示',
  maintenance_transferred: '维护者转移',
  adaptation_pending: '场景待适配',
}

export function list(params?: {
  unreadOnly?: boolean
  page?: number
  pageSize?: number
}) {
  // 后端分页参读 snake_case(page_size);此前直传 camelCase 被忽略,
  // 落默认 50 —— 「每页 10 实显 13」的根因。与 executions/users 的
  // 映射同款,响应信封仍 camelCase。
  return http
    .get<NotificationList>('/notifications', {
      params: {
        ...(params?.unreadOnly ? { unread_only: true } : {}),
        ...(params?.page != null ? { page: params.page } : {}),
        ...(params?.pageSize != null ? { page_size: params.pageSize } : {}),
      },
    })
    .then((r) => r.data)
}

export function markRead(ids: number[] | null) {
  return http
    .post<{ marked: number }>('/notifications/read', { ids })
    .then((r) => r.data)
}

export function unreadCount() {
  return http.get<UnreadCount>('/notifications/unread-count').then((r) => r.data)
}

export function getPreferences() {
  return http.get<{ off: SwitchableType[] }>('/notifications/preferences')
    .then((r) => r.data)
}

export function putPreferences(off: SwitchableType[]) {
  return http.put<{ off: SwitchableType[] }>('/notifications/preferences', { off })
    .then((r) => r.data)
}

export function postAnnouncement(body: { title: string; body: string; hours: number }) {
  return http
    .post<{ delivered: number }>('/notifications/announcements', body)
    .then((r) => r.data)
}
