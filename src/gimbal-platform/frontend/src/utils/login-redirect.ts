/**
 * login-redirect.ts — 登录后回跳地址的口径(登录页 URL 上的 ?redirect=)。
 *
 * 两个来源:
 * - 路由守卫:游客打开受保护的深链接 → /login?redirect=<原地址>。不带账号,
 *   谁登录都跳回去(深链接的本意;没权限的话目标页自己出「无权访问」);
 * - 401 拦截器:会话中断(令牌过期且刷新不成)→ 另带 redirect_for=<当时的
 *   账号>。只对这个账号生效:同机换一个人登录,不把他带回上一个账号所在的
 *   页面(此前不带账号 —— 换账号登录后被带回上一个账号的项目,顶栏切换器
 *   挂着「项目 #26」)。
 * 回跳只认站内路径(以 / 开头、且不是 // 开头),其余一律 /home。
 */

export const LOGIN_PATH = '/login'
export const HOME_PATH = '/home'
export const REDIRECT_QUERY = 'redirect'
export const REDIRECT_FOR_QUERY = 'redirect_for'

function isSitePath(value: unknown): value is string {
  return typeof value === 'string' && value.startsWith('/') && !value.startsWith('//')
}

/** 会话中断时跳登录页用的地址:回跳地址 + 它属于哪个账号(没有用户名就不带)。 */
export function loginLocation(target: string, owner: string | null | undefined): {
  path: typeof LOGIN_PATH
  query: Record<string, string>
} {
  const query: Record<string, string> = {}
  if (isSitePath(target)) query[REDIRECT_QUERY] = target
  if (owner) query[REDIRECT_FOR_QUERY] = owner
  return { path: LOGIN_PATH, query }
}

/** 登录成功后去哪:不带账号的回跳照跳;带账号的只对同一个账号生效。 */
export function resolveLoginRedirect(
  query: Record<string, unknown>,
  username: string | null | undefined,
): string {
  const target = query[REDIRECT_QUERY]
  const owner = query[REDIRECT_FOR_QUERY]
  if (!isSitePath(target)) return HOME_PATH
  if (typeof owner === 'string' && owner !== '' && owner !== (username ?? '')) return HOME_PATH
  return target
}
