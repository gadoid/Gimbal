/**
 * api/project_tokens.ts —— authz M2b Q2 项目令牌 client。
 *
 * 契约对齐后端 app/routers/project_tokens.py(前缀 /projects/{pid}/tokens):
 * - 项目令牌 = 以「项目用户」权限访问单个项目的外部调用身份,执行恒用
 *   项目凭证;问责主体 principal(= 负责人,0075 改名)= 指定的
 *   一位项目管理员;holderPending 只留换绑待确认工作流字段;
 * - 门 = 项目管理员 ∨ Admin+(公共项目 409);
 * - 换绑:目标 = 本人立即生效,否则待目标确认(accept / decline 仅目标本人)。
 * 明文与回调签名密钥只在签发 / 重新生成 / 轮换响应里出现一次。
 */
import http from './http'
import type {
  AccessTokenDetail, AccessTokenListItem, ScopePayload, TokenCreatedOut,
  UnsatisfiedTask,
} from './access-tokens'

export interface ProjectTokenHolder {
  projectId: number
  /** 0075 问责主体 = 负责人(原 holderId;holder_id 列随 0075 删) */
  principalId: number
  principalName: string | null
  /** 换绑待确认工作流(列保留,确认前令牌按原负责人状态可用) */
  holderPendingId: number | null
  holderPendingName: string | null
  /** 负责人是否合格(存在 / 启用 / 仍是项目管理员);不合格 = 令牌 401 */
  principalValid: boolean
  principalProblem: string | null
}

/** 项目令牌的位名(与后端登记逐一对应,授权体系切片 2b ②;适配在
 *  utils/rowCaps.ts)。setCallback / rotateSecret 这一面没有入口,照登记列出。 */
export const PROJECT_TOKEN_BITS = [
  'renew', 'regenerate', 'rescope', 'setCallback', 'rotateSecret',
  'rebind', 'revoke', 'accept', 'decline',
] as const
export type ProjectTokenCapabilities = Record<(typeof PROJECT_TOKEN_BITS)[number], boolean>

export type ProjectTokenItem = Omit<AccessTokenListItem, 'kind'> & {
  kind: 'project'
  /** 行能力位(授权体系切片 2b ②起下发):签发类与吊销、接任、拒绝各是一个位;
   *  前端据此显隐行内动作,不按负责人 / 状态自推 */
  capabilities?: ProjectTokenCapabilities
} & ProjectTokenHolder

export type ProjectTokenDetail = Omit<AccessTokenDetail, 'kind'> & {
  kind: 'project'
  capabilities?: ProjectTokenCapabilities
} & ProjectTokenHolder

export interface ProjectTokenList {
  items: ProjectTokenItem[]
  quota: { used: number; limit: number }
}

export interface ProjectScopeCandidates {
  aliases: string[]
  auths: { id: number; alias: string; slot: string }[]
}

function base(pid: number): string {
  return `/projects/${pid}/tokens`
}

export function listProjectTokens(pid: number): Promise<ProjectTokenList> {
  return http.get<ProjectTokenList>(base(pid)).then((r) => r.data)
}

export function getProjectScopeCandidates(pid: number): Promise<ProjectScopeCandidates> {
  return http.get<ProjectScopeCandidates>(`${base(pid)}/scope-candidates`)
    .then((r) => r.data)
}

export function createProjectToken(pid: number, body: {
  name: string
  ttlDays?: number
  callbackUrl?: string | null
  scope: ScopePayload
  principalId?: number | null
}): Promise<TokenCreatedOut> {
  return http.post<TokenCreatedOut>(base(pid), body).then((r) => r.data)
}

export function getProjectToken(pid: number, id: number): Promise<ProjectTokenDetail> {
  return http.get<ProjectTokenDetail>(`${base(pid)}/${id}`).then((r) => r.data)
}

export function renewProjectToken(pid: number, id: number, ttlDays: number) {
  return http.post<{ id: number; expiresAt: string | null }>(
    `${base(pid)}/${id}/renew`, { ttlDays }).then((r) => r.data)
}

export function regenerateProjectToken(pid: number, id: number): Promise<TokenCreatedOut> {
  return http.post<TokenCreatedOut>(`${base(pid)}/${id}/regenerate`)
    .then((r) => r.data)
}

export function putProjectTokenScope(
  pid: number, id: number, scope: ScopePayload, dryRun = false,
): Promise<{ unsatisfied: UnsatisfiedTask[] }> {
  return http.put<{ unsatisfied: UnsatisfiedTask[] }>(
    `${base(pid)}/${id}/scope`, scope, { params: dryRun ? { dryRun: true } : {} })
    .then((r) => r.data)
}

export function revokeProjectToken(pid: number, id: number) {
  return http.delete<{ id: number; revoked: boolean; pendingTasks: { id: number; name: string }[] }>(
    `${base(pid)}/${id}`).then((r) => r.data)
}

export interface HolderOut {
  id: number
  principalId: number
  holderPendingId: number | null
  pending?: boolean
}

export function rebindProjectTokenHolder(pid: number, id: number, userId: number): Promise<HolderOut> {
  return http.put<HolderOut>(`${base(pid)}/${id}/holder`, { userId })
    .then((r) => r.data)
}

export function acceptProjectTokenHolder(pid: number, id: number): Promise<HolderOut> {
  return http.post<HolderOut>(`${base(pid)}/${id}/holder/accept`).then((r) => r.data)
}

export function declineProjectTokenHolder(pid: number, id: number): Promise<HolderOut> {
  return http.post<HolderOut>(`${base(pid)}/${id}/holder/decline`).then((r) => r.data)
}
