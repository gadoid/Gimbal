/**
 * 能力 → 人话(无权解释用;授权体系切片 2c,方案 §5.6)。
 *
 * 键集手抄自后端两处单源,那边增删要同步改这里
 * (src/utils/__tests__/capabilityText.test.ts 把守本文件内部的完整性;
 * 与后端的对拍靠人工,同 authz_expected.yaml 的快照口径):
 *  - 平台能力:表 A(routers/_ownership.py 的 CAPABILITIES)—— 路由
 *    meta.requiresCap 与 auth.can() 的入参。holder = 表 A 里持有它的角色;
 *  - 容器能力:policies/__init__.py 的 CAPABILITY_MATRIX ——
 *    ProjectContext.capabilities 的键,项目模块的可见性读它。
 * 认不出的键回落原始串:后端新增能力而这里漏改时,提示退化成键名,不报错。
 */
export interface CapabilityText {
  label: string
  /** 谁持有这项能力(称谓按 D11:用户 / 技术运营 / 超级管理员)。 */
  holder: string
}

export const CAPABILITY_TEXT: Record<string, CapabilityText> = {
  'users.manage': { label: '用户管理', holder: '仅超级管理员' },
  'ops.write': { label: '技术运营(服务注册、环境、部署、变更适配等运维面)', holder: '技术运营及以上' },
  'alias.write': { label: '别名管理', holder: '技术运营及以上' },
}

export const CONTAINER_CAPABILITY_LABEL: Record<string, string> = {
  scenario: '场景',
  suite: '场景集',
  report_definition: '报告定义',
  integration_template: '集成模板',
  account_combo: '账户组合',
  project_carry: '项目 Carry',
  project_default_environment: '项目默认环境',
  project_exec_config: '项目执行配置',
  project_credential_pool: '项目凭证池',
  project_token: '项目令牌',
  execution: '执行',
  member_management: '成员管理',
  project_lifecycle: '项目生命周期',
}

/** 平台能力的人话;认不出的键给 null(调用方回落原始串)。 */
export function capabilityText(cap: string): CapabilityText | null {
  return CAPABILITY_TEXT[cap] ?? null
}

/** 容器能力的人话;认不出的键回落原始串。 */
export function containerCapabilityLabel(cap: string): string {
  return CONTAINER_CAPABILITY_LABEL[cap] ?? cap
}
