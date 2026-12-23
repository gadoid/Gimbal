/**
 * api/project_credentials.ts —— 项目凭证(账户池)client。
 *
 * 契约对齐后端 app/routers/project_credentials.py(registry 重构对称化):
 * - 项目凭证 = 归属项目的登录账户(auth_accounts.project_id;system,
 *   env, username) 唯一;只有项目管理员能写(表 C credential.manage,
 *   Admin+ 不旁路),成员只读且 **无用户名**(username='',密码恒掩码;
 *   无明文出口);
 * - 一处改密处处生效(条目 ref 共享);登录地址在环境×系统实例;
 * - 公共项目 409 public_project_no_credentials(无成员,凭证无意义)。
 */
import http from './http'
import type {
  AuthReferences, AuthSession, AuthSessionCreateIn, AuthSessionPatchIn, TestResult,
} from './auth_sessions'

/** 项目凭证的位名(与后端登记逐一对应,授权体系切片 2b ④;适配在
 *  utils/rowCaps.ts)。 */
export const PROJECT_CREDENTIAL_BITS = ['edit', 'delete', 'setDefault', 'probe'] as const
export type ProjectCredentialCapabilities = Record<
  (typeof PROJECT_CREDENTIAL_BITS)[number], boolean>

/** 项目凭证行:个人凭证行的形状,多一个行能力位键。 */
export type ProjectCredentialRow = AuthSession & {
  /** 行能力位(授权体系切片 2b ④起下发):前端据此显隐行内动作 */
  capabilities?: ProjectCredentialCapabilities
}

/** 列表回包。面级 canManage 随授权体系切片 1g 退役:写面的显隐读项目
 *  context 的 credential.manage(与后端写门同一个键)。 */
export interface ProjectCredentialList {
  items: ProjectCredentialRow[]
}

function base(projectId: number): string {
  return `/projects/${projectId}/credentials`
}

export function listProjectCredentials(projectId: number): Promise<ProjectCredentialList> {
  return http.get<ProjectCredentialList>(base(projectId)).then((r) => r.data)
}

export function createProjectCredential(
  projectId: number, payload: AuthSessionCreateIn,
): Promise<AuthSession> {
  return http.post<AuthSession>(base(projectId), payload).then((r) => r.data)
}

export function patchProjectCredential(
  projectId: number, id: number, payload: AuthSessionPatchIn,
): Promise<AuthSession> {
  return http.patch<AuthSession>(`${base(projectId)}/${id}`, payload)
    .then((r) => r.data)
}

export function setProjectCredentialDefault(
  projectId: number, id: number,
): Promise<AuthSession> {
  return http.post<AuthSession>(`${base(projectId)}/${id}/default`)
    .then((r) => r.data)
}

export function removeProjectCredential(
  projectId: number, id: number,
): Promise<void> {
  return http.delete(`${base(projectId)}/${id}`).then(() => undefined)
}

/** 被引用反查(与个人池 GET /auths/{id}/references 同一回包形状):谁在装载
 *  这个项目账户 —— ref 到它的身份条目 + 经条目取到凭据的场景;场景名按查看
 *  权限过滤,不可见的只计数。任意成员可读(表 C credential.read)。 */
export function getProjectCredentialReferences(
  projectId: number, id: number,
): Promise<AuthReferences> {
  return http.get<AuthReferences>(`${base(projectId)}/${id}/references`)
    .then((r) => r.data)
}

export function testProjectCredential(
  projectId: number, id: number,
): Promise<TestResult> {
  return http.post<TestResult>(`${base(projectId)}/${id}/test`)
    .then((r) => r.data)
}
