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
  AccessTokenDetail, AccessTokenListItem, CheckCallIn, CheckCallOut, ScopePayload,
  TokenCreatedOut, UnsatisfiedTask,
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
 *  utils/rowCaps.ts)。setCallback / rotateSecret 的入口在行上的 ⋯ 菜单
 *  (与个人令牌同一套做法:设置回调时若还没有签名密钥会自动生成,密钥明文
 *  只在响应里出现一次)。setAdhoc(第五步 5-1 · Q07)= 临时调用授予开关,
 *  与签发类同档(token.manage ∧ 未吊销)。 */
export const PROJECT_TOKEN_BITS = [
  'renew', 'regenerate', 'rescope', 'setCallback', 'rotateSecret', 'setAdhoc',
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
  /** 签发时即授予临时调用(缺省不授予;第五步 5-1 · Q07) */
  allowAdhoc?: boolean
}): Promise<TokenCreatedOut> {
  return http.post<TokenCreatedOut>(base(pid), body).then((r) => r.data)
}

/** 临时调用授予开关(第五步 5-1 · Q07):项目令牌缺省不可发起临时调用
 *  (POST /runs 带 steps),项目管理员在这里开 / 关;已吊销 409 `token_revoked`,
 *  值没变时幂等、不写审计。发起时身份与账户只在项目凭证池取用、执行配置
 *  只认本项目的行、执行属主 = 负责人。 */
export function putProjectTokenAdhoc(
  pid: number, id: number, allowed: boolean,
): Promise<{ id: number; allowAdhoc: boolean }> {
  return http.put(`${base(pid)}/${id}/adhoc`, { allowed }).then((r) => r.data)
}

/** 项目令牌「检查调用」(第五步 5-2):与个人令牌同一个后端核心;门同读面
 *  (token.read)。标准 / RAW 按令牌所属项目的凭证池与执行配置口径预检;
 *  临时调用只在这枚令牌被授予时给(未授予 403 adhoc_not_granted)。 */
export function checkCallProjectToken(
  pid: number, id: number, body: CheckCallIn,
): Promise<CheckCallOut> {
  return http.post<CheckCallOut>(`${base(pid)}/${id}/check-call`, body).then((r) => r.data)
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

/** 改回调地址(与个人令牌同一核心):设置地址时若还没有签名密钥则自动生成,
 *  明文一次性随响应返回(`callbackSecret`);传 null = 清空地址、保留密钥。
 *  回调主机不在白名单内 422;已吊销令牌 409。 */
export function putProjectTokenCallback(
  pid: number, id: number, url: string | null,
): Promise<{ id: number; callbackUrl: string | null; callbackSecret?: string | null }> {
  return http.put(`${base(pid)}/${id}/callback`, { url }).then((r) => r.data)
}

/** 轮换签名密钥:新明文一次性返回;在途投递行按新密钥签发。 */
export function rotateProjectTokenSecret(
  pid: number, id: number,
): Promise<{ id: number; callbackSecret: string }> {
  return http.post(`${base(pid)}/${id}/callback-secret/rotate`).then((r) => r.data)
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
