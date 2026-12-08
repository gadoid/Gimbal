/** users.ts — typed wrappers around /api/users/* endpoints. */
import http from './http'
import type { UserPublic } from './auth'
import type { PlatformRole } from '@/utils/platformRole'

/** 平台用户行的能力位(授权体系切片 2d,方案 §4.6「平台用户」)。位名与后端
 *  app/schemas/user.py 的 UserCapabilities 逐一对应;与 PATCH / DELETE /users
 *  两个写端点出自同一组表 D 函数(app/authz/grants.py 的平台角色规则)——
 *  位为真端点必放行,位为假端点必拒绝。缺位一律只读(旧后端、/auth/me)。 */
export interface UserCapabilities {
  /** 改昵称:持 users.manage 对任何一行,或本人对自己 */
  editProfile: boolean
  /** 还有别的角色可落(末位在职超管只能保持现角色 → 假);可选项见 grantableRoles */
  setRole: boolean
  /** 停用:不是本人,且操作之后平台仍有在职的用户管理者;只对在职的行 */
  deactivate: boolean
  /** 启用:不是本人;只对已停用的行 */
  activate: boolean
  /** 删除:不是本人,且操作之后平台仍有在职的用户管理者 */
  delete: boolean
  /** 重置密码:持 users.manage 对任何一行,或本人对自己 */
  resetPassword: boolean
}

/** 位名表(对拍见 utils/__tests__/rowCaps.test.ts) */
export const USER_BITS: readonly (keyof UserCapabilities)[] = [
  'editProfile', 'setRole', 'deactivate', 'activate', 'delete', 'resetPassword',
]

/** 用户管理面的一行:公共字段 + 行能力位。/auth/me 的用户对象不带后三项。 */
export type UserOut = UserPublic & {
  capabilities?: UserCapabilities
  /** 这次能落的角色;末位在职超管只剩现角色 */
  grantableRoles?: PlatformRole[] | null
  /** 撤销资格不成立时后端给的人话;能做或与请求者无关时为空 */
  blockedReason?: string | null
}

export interface UserCreateIn {
  username: string
  password: string
  display_name?: string
  /** 三级角色:user | admin | super_admin(后端权威;is_admin 已退役) */
  role?: 'user' | 'admin' | 'super_admin'
}

export interface UserPatchIn {
  display_name?: string
  role?: 'user' | 'admin' | 'super_admin'
  is_active?: boolean
  new_password?: string
}

export interface ResetPasswordOut {
  user_id: number
  username: string
  new_password: string
}

/** M4 Page 信封(§6.3)。 */
export interface UsersPage {
  items: UserOut[]
  total: number
  page: number
  pageSize: number
}

export function list(params?: {
  q?: string
  role?: string
  page?: number
  page_size?: number
}) {
  return http.get<UsersPage>('/users', { params }).then((r) => r.data)
}

/** 全量便利(编排 users-card 等小池消费方)。 */
export function listAll() {
  return list({ page: 1, page_size: 200 }).then((p) => p.items)
}

export function create(payload: UserCreateIn) {
  return http.post<UserOut>('/users', payload).then((r) => r.data)
}

/** 管理面按 id 取单个用户(users.manage;钻取子页标题等)。 */
export function get(userId: number) {
  return http.get<UserOut>(`/users/${userId}`).then((r) => r.data)
}

export function patch(userId: number, payload: UserPatchIn) {
  return http.patch<UserOut>(`/users/${userId}`, payload).then((r) => r.data)
}

export function resetPassword(userId: number) {
  return http
    .post<ResetPasswordOut>(`/users/${userId}/reset-password`)
    .then((r) => r.data)
}

/** 删除用户(P2-2 处置三选一;缺省 publicize)。 */
export function remove(
  userId: number,
  disposal?: { disposal: 'publicize' | 'transfer' | 'purge'; transfer_to?: number },
) {
  return http
    .delete(`/users/${userId}`, { data: disposal })
    .then((r) => r.data)
}
