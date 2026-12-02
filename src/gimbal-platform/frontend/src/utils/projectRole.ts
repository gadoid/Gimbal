/**
 * 项目角色展示(authz M2b Q1 + DP-05 文案统一 2026-12-02):
 * admin 项目管理员 / member 开发者 / user 只读成员(只读 + 执行)。
 * 徽章 / 下拉 / 筛选 Tab / 统计卡 / CSV 全部消费本表 —— 单点,
 * 面板内不得再写第二份角色文案。
 */
import type { ProjectRole } from '@/api/projects'

export const PROJECT_ROLE_LABEL: Record<ProjectRole, string> = {
  admin: '项目管理员', member: '开发者', user: '只读成员',
}

export function projectRoleLabel(role: string | null | undefined): string {
  if (!role) return ''
  return PROJECT_ROLE_LABEL[role as ProjectRole] ?? role
}
