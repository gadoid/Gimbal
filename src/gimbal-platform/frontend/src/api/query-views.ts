/**
 * query-views.ts — 动态取数源行集拉取(2026-09-07 spec §7,Task 9)。
 *
 * 消费 Task 7 的 rows 路由:`GET /api/query-views/{name}/rows`
 * (platform 代理 → query_view_runner;L1/L2 缓存 + 熔断 + stale 回退)。
 * 错误经 http.ts 拦截器归一为 ApiError 抛出(detail.code 进 error.code —
 * 字符串码如 sut_auth_expired 由 normalizeError 透传,§7.5 降级判定面)。
 */
import http from './http'
import type { ParticipantOverride } from './runs'

/** 画布的调试条件(第三步第三片 · 画布,台账 §3.154):与发起 / 预检 / 生效预览
 *  同一组入参 —— 取数走后端同一个解析入口,相同入口条件下取数、预览与执行
 *  是同一份结论。不带 = 执行面未显式选配置时的那一条链。 */
export interface QueryDebugConditions {
  /** 当前认定的生效方案(与预览同源;缺省由后端回落默认方案) */
  schemeId?: string | null
  credentialSource?: 'personal' | 'project'
  execConfigId?: number
  execConfigMode?: 'project_default'
  /** 新版交互契约标记(改造计划 S05;§3.199 接上宿主):与预检 / 预览 / 发起同一个
   *  字段,由 utils/run-precheck 的 execChoiceToRequest 并入 */
  execConfigContract?: 'v2'
  /** 调试期的临时调整 [{key, service, identity}];GET 没有请求体,以 JSON 串走 */
  participantOverrides?: ParticipantOverride[]
}

export interface QueryViewRowsResult {
  view: string
  rows: Array<Record<string, unknown>>
  truncated: boolean
  fetched_at: string
  cached: boolean
  stale: boolean
}

/** §13.3 索引代理消费:参数段据 query_params 渲染。 */
export interface QueryViewIndexEntry {
  name: string
  endpoint_id: string
  method: string
  path: string
  params: Record<string, unknown>
  query_params: string[]
  items: string
  label: string
  columns: string[]
  query_safe: boolean
  missing_required: string[]
}

export async function fetchQueryViewIndex(): Promise<QueryViewIndexEntry[]> {
  const { data } = await http.get('/query-views')
  return data.items
}

export async function fetchQueryViewRows(
  name: string,
  opts: {
    refresh?: boolean
    /** 01-04 上下文通道(推荐):已保存场景 + 步骤位 → 后端按执行链
     * 同款解析地址(身份/标签链/部署表);与 serviceUrl 显式覆盖二选一。 */
    scenarioId?: string | null
    stepIndex?: number
    /** 显式覆盖通道(调试/私有 SUT 直连);给定时后端跳过上下文解析 */
    serviceUrl?: string
    queryAlias?: string | null
    /** 调用步骤的服务名(同源兜底:与视图声明的 service 不符 → 后端 422) */
    service?: string | null
    /** §13.5 点击期参数(序列化为 JSON-object 字符串查询参;空对象不携带) */
    params?: Record<string, unknown>
  } & QueryDebugConditions = {},
): Promise<QueryViewRowsResult> {
  const { data } = await http.get(`/query-views/${encodeURIComponent(name)}/rows`, {
    params: {
      refresh: opts.refresh ? 1 : 0,
      ...(opts.scenarioId ? { scenarioId: opts.scenarioId } : {}),
      ...(opts.stepIndex !== undefined ? { stepIndex: opts.stepIndex } : {}),
      ...(opts.serviceUrl ? { service_url: opts.serviceUrl } : {}),
      ...(opts.queryAlias ? { query_alias: opts.queryAlias } : {}),
      ...(opts.service ? { service: opts.service } : {}),
      ...(opts.params && Object.keys(opts.params).length
        ? { params: JSON.stringify(opts.params) } : {}),
      ...(opts.schemeId ? { schemeId: opts.schemeId } : {}),
      ...(opts.credentialSource ? { credentialSource: opts.credentialSource } : {}),
      ...(opts.execConfigId != null ? { execConfigId: opts.execConfigId } : {}),
      ...(opts.execConfigMode ? { execConfigMode: opts.execConfigMode } : {}),
      ...(opts.participantOverrides?.length
        ? { participantOverrides: JSON.stringify(opts.participantOverrides) } : {}),
    },
  })
  return data
}
