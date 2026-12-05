/**
 * integrationSubscription.ts — 订阅「暂停 / 启动」的可用判据(单源)。
 *
 * authz 实现评审(前端门控②):项目集成列表(IntegrationsModule)与详情页
 * (IntegrationDetail)此前各写一份且口径相反 —— 列表 = 本人已订阅,详情 =
 * 项目写权。以后端为准:routers/integration.py 的
 * ``POST /integration/tasks/{id}/subscription/pause|resume`` 是订阅者
 * 自暂停 / 自恢复,只要求模板可见 + 本人订阅行存在(``_subscribable`` →
 * ``_my_subscription``),**不看项目写权**;开发者与只读成员的订阅同样
 * 归本人管。项目归档起冻结写面(§13.1),与列表页既有口径一致。
 */
import type { IntegrationTaskItem } from '@/api/integration'

/** 本人已订阅 ∧ 项目活跃 → 可暂停 / 恢复自己的实例。projectStatus 缺省
 *  (项目上下文未就绪 / 读取失败)一律 false:读不到上下文时不猜权限。 */
export function canToggleSubscriptionPause(
  task: Pick<IntegrationTaskItem, 'subscribed'> | null | undefined,
  projectStatus: string | undefined,
): boolean {
  return task?.subscribed === true && projectStatus === 'active'
}
