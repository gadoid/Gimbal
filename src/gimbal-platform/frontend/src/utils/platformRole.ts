/**
 * 平台角色展示(authz W1 三级角色;授权体系切片 2c 的 D11 称谓统一):
 * user 用户 / admin 技术运营 / super_admin 超级管理员。
 *
 * 「管理员」一词双义(平台 admin 与项目 admin),界面文案不出现裸的「管理员」:
 * 平台侧用本表,项目侧用 utils/projectRole.ts(项目管理员 / 开发者 / 只读成员)。
 * 徽章 / 个人资料 / 用户管理 / 审计详情全部消费本表,组件内不得再写第二份。
 */
export type PlatformRole = 'user' | 'admin' | 'super_admin'

export const PLATFORM_ROLE_LABEL: Record<PlatformRole, string> = {
  user: '用户', admin: '技术运营', super_admin: '超级管理员',
}

/** 历史角色值(W1 之前的三级 user | member | admin):只有审计旧行会命中。 */
const LEGACY_ROLE_LABEL: Record<string, string> = { member: '成员' }

/** 缺位回空串;认不出的值显示原始串。 */
export function platformRoleLabel(role: string | null | undefined): string {
  if (!role) return ''
  return PLATFORM_ROLE_LABEL[role as PlatformRole] ?? LEGACY_ROLE_LABEL[role] ?? role
}
