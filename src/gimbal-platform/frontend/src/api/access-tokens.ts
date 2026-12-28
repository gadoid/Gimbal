/**
 * access-tokens.ts — 访问令牌 API(webhook v4 §5.1)。
 *
 * 一组接口管个人与平台两类令牌;三处入口(个人设置、集成页平台令牌、
 * 用户管理页 admin 视图)复用同一组接口与组件。明文与回调签名密钥只
 * 在创建/重新生成/轮换响应里出现一次(D10)。
 */
import http from '@/api/http'

export type TokenKind = 'personal'
export type TokenStatus = 'active' | 'expired' | 'invalidated' | 'revoked'

export interface AccessTokenListItem {
  id: number
  kind: TokenKind
  name: string
  tokenHint: string
  status: TokenStatus
  invalidatedReason: string | null
  invalidationNote: string | null
  expiresAt: string | null
  invalidatedAt: string | null
  revokedAt: string | null
  lastUsedAt: string | null
  createdAt: string | null
  callbackUrl: string | null
  callbackSecretSet: boolean
  /** 派生提示:已设回调但密钥不可用(FERNET_KEY 轮换)→ 请轮换 */
  signingKeyUsable: boolean | null
  /** 可否发起临时调用(第五步 5-1 · Q07):个人令牌签发即授予;项目令牌缺省
   *  不授予,项目管理员显式开启。旧后端 / 旧缓存没有这个键 = 未知,按未授予展示 */
  allowAdhoc?: boolean
  scopeCounts: { aliases: number; auths: number }
  taskCounts: { total: number; unsatisfied: number }
  /** admin `all=1` 视图附带(0075:问责主体 = 属主本人) */
  principalId?: number
  principalName?: string
  /** 平台令牌列表附带:签发人(created_by;签发人已删/属主个人令牌不带) */
  issuerName?: string
}

export interface TokenListEnvelope {
  items: AccessTokenListItem[]
  quota: { used: number; limit: number }
}

export interface ScopeCandidate {
  alias: string
}

export interface AuthCandidate {
  id: number
  alias: string
}

export interface ScopeCandidates {
  aliases: string[]
  auths: AuthCandidate[]
}

export interface ScopePayload {
  aliases: string[]
  authIds: number[]
}

export interface TokenCreatedOut {
  id: number
  /** 一次性明文(gtk_…);关闭对话框后无法再查看 */
  token: string
  callbackSecret?: string | null
  expiresAt?: string | null
}

export interface TokenScopeMissingItem {
  kind: 'alias' | 'auth'
  name: string
  deleted: boolean
}

export interface TokenTaskPrecheck {
  id: number
  name: string
  cronText: string
  triggerCron: string
  /** 行归属项目(切片 12:详情走项目路径,深链 ?projectId= 寻址) */
  projectId?: number | null
  satisfied: boolean
  missing: TokenScopeMissingItem[]
  hint: string
}

export interface TokenRecentCall {
  id: number
  action: string
  at: string | null
  denied: boolean
  reason?: string | null
  scenarioName?: string | null
  fn?: string | null
  executionId?: number | null
  clientRef?: string | null
  status?: string
  outOfScope?: boolean
}

export interface AccessTokenDetail extends AccessTokenListItem {
  scope: { aliases: string[]; auths: AuthCandidate[] }
  tasks: TokenTaskPrecheck[]
  recentCalls: TokenRecentCall[]
}

export interface UnsatisfiedTask {
  id: number
  name: string
  missing: TokenScopeMissingItem[]
}

export function listAccessTokens(
  kind: TokenKind | 'all',
  opts?: { all?: boolean; owner?: number; ownerName?: string; status?: TokenStatus },
): Promise<TokenListEnvelope> {
  // kind='all' 仅 admin ?all=1 视图有效(后端不按类型收窄);
  // ownerName = 用户名/昵称模糊(评审 P2-6:管理员通常不知道数字 id)
  return http
    .get<TokenListEnvelope>('/access-tokens', {
      params: { kind, all: opts?.all || undefined,
                owner: opts?.owner, ownerName: opts?.ownerName || undefined,
                status: opts?.status },
    })
    .then((r) => r.data)
}

export function getScopeCandidates(kind: TokenKind): Promise<ScopeCandidates> {
  return http
    .get<ScopeCandidates>('/access-tokens/scope-candidates', {
      params: { kind },
    })
    .then((r) => r.data)
}

export function createAccessToken(body: {
  kind: TokenKind
  name: string
  ttlDays: number
  callbackUrl?: string | null
  scope: ScopePayload
}): Promise<TokenCreatedOut> {
  return http.post<TokenCreatedOut>('/access-tokens', body).then((r) => r.data)
}

/** 检查调用(页面稿 P13;第五步 5-2):三种调用种类 */
export type CheckCallKind = 'standard' | 'raw' | 'adhoc'

/** 检查调用的入参 = 一次临时选择(不落任何对象);字段名与 POST /api/runs 同名 */
export interface CheckCallIn {
  kind: CheckCallKind
  /** 标准 / RAW 的场景;缺省 = 只给字段清单与占位示例,不做预检 */
  scenarioId?: string | null
  /** 标准:方案编号,缺省 = 默认方案;RAW 忽略(恒 "raw") */
  schemeId?: string | null
  execConfigId?: number | null
  execConfigMode?: 'project_default' | null
  participantOverrides?: { key: string; service: string; identity: string }[] | null
  stepTo?: number | null
}

export interface CheckCallField {
  name: string
  type: string
  required?: boolean
  description: string
}

export interface CheckCallOut {
  kind: CheckCallKind
  /** 发到哪:三种都是 POST /api/runs(主机由界面按当前站点补) */
  path: string
  tokenKind: string
  /** 这枚令牌可否发起临时调用(项目令牌须显式授予) */
  allowAdhoc: boolean
  /** 该种类当前受支持的请求字段(白名单) */
  fields: CheckCallField[]
  /** 脱敏示例的请求体:所选即所是,其余占位;没有凭证、没有令牌明文 */
  example: Record<string, unknown>
  notes: string[]
  /** 选了场景时按这枚令牌范围的预检结论(与 POST /api/run/precheck 单条同形) */
  precheck: Record<string, unknown> | null
  /** 可跑 / 不可跑;没选场景与临时调用 = null */
  runnable: boolean | null
  /** 不可跑的原因(码 = 派发面会拒的那个码) */
  blocking: { code: string; message: string }[]
  /** 令牌范围缺项 */
  scopeMissing: { kind: string; name: string; deleted: boolean }[]
}

/** 个人令牌「检查调用」:只读;门同详情;未授予临时调用的令牌要 adhoc → 403 */
export function checkCallToken(id: number, body: CheckCallIn): Promise<CheckCallOut> {
  return http.post<CheckCallOut>(`/access-tokens/${id}/check-call`, body).then((r) => r.data)
}

export function getAccessToken(id: number): Promise<AccessTokenDetail> {
  return http.get<AccessTokenDetail>(`/access-tokens/${id}`).then((r) => r.data)
}

export function putTokenScope(
  id: number, scope: ScopePayload, dryRun = false,
): Promise<{ unsatisfied: UnsatisfiedTask[] }> {
  return http
    .put<{ unsatisfied: UnsatisfiedTask[] }>(`/access-tokens/${id}/scope`,
      scope, { params: dryRun ? { dryRun: 1 } : {} })
    .then((r) => r.data)
}

export function renewAccessToken(id: number, ttlDays: number): Promise<{ id: number; expiresAt: string | null }> {
  return http
    .post(`/access-tokens/${id}/renew`, { ttlDays })
    .then((r) => r.data)
}

export function regenerateAccessToken(id: number): Promise<TokenCreatedOut> {
  return http.post<TokenCreatedOut>(`/access-tokens/${id}/regenerate`)
    .then((r) => r.data)
}

export function putTokenCallback(
  id: number, url: string | null,
): Promise<{ id: number; callbackUrl: string | null; callbackSecret?: string | null }> {
  return http
    .put(`/access-tokens/${id}/callback`, { url })
    .then((r) => r.data)
}

export function rotateCallbackSecret(id: number): Promise<{ id: number; callbackSecret: string }> {
  return http
    .post(`/access-tokens/${id}/callback-secret/rotate`)
    .then((r) => r.data)
}

export function invalidateAccessToken(
  id: number, note?: string,
): Promise<{ id: number; status: TokenStatus }> {
  return http
    .post(`/access-tokens/${id}/invalidate`, { note: note ?? null })
    .then((r) => r.data)
}

export function revokeAccessToken(id: number): Promise<{
  id: number; revoked: boolean
  pendingTasks: { id: number; name: string }[]
}> {
  return http.delete(`/access-tokens/${id}`).then((r) => r.data)
}
