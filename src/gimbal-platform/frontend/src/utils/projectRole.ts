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

/** 侧栏权限摘要的角色段(只用于展示):角色名词跟 myRole 走,括注说明这一级
 *  在项目里能做什么(开发者可写;只读成员按有无执行位标注)。授权体系切片
 *  2c 起是本表唯一的带括注出口 —— 角色字面量的比较留在这个豁免文件里,
 *  组件不写。认不出的角色回空串,调用处自行兜底。 */
export function projectRoleSummary(
  role: string | null | undefined, canExecute: boolean,
): string {
  if (role === 'admin') return PROJECT_ROLE_LABEL.admin
  if (role === 'member') return '开发者(可写)'
  if (role === 'user') return canExecute ? '只读成员(只读 + 执行)' : '只读'
  return ''
}
