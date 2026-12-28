// authzText.ts — 授权看板的文案与纯函数(授权体系第 3 期;行为稿 §8.3)。
//
// 看板不是策略来源:谁能做什么一律读后端参照端点的求值结果;这里只有
// 「键 → 人话」的标签表,和把求值结果排成表格的纯函数,不做任何判定。
//
// 键集手抄自后端人工审定快照(tests/authz_expected.yaml 的 table_c 段与
// row_rules 段,与 utils/capabilityText.ts 同一口径):那边增删了键而这里
// 没跟,__tests__/authzText.test.ts 即红。认不出的键回落原键,不报错。
import type {
  AuthzKind, RefBehavior, RefCell, RefColumn, RefRowBit, RefRowColumn,
  RefRowVerdict, RefVerdict,
} from '@/api/adminAuthz'
import { CAPABILITY_TEXT, containerCapabilityLabel } from '@/utils/capabilityText'
import { platformRoleLabel } from '@/utils/platformRole'
import { projectRoleLabel } from '@/utils/projectRole'

// ── 容器 ──────────────────────────────────────────────────────────

export const AUTHZ_KIND_LABEL: Record<AuthzKind, string> = {
  private: '私有空间', public: '公共库', normal: '普通项目',
}

export function authzKindLabel(kind: string): string {
  return AUTHZ_KIND_LABEL[kind as AuthzKind] ?? kind
}

// ── 表 C:行为键 ───────────────────────────────────────────────────

export const BEHAVIOR_LABEL: Record<string, string> = {
  'project.read': '查看项目',
  'project.update': '修改项目',
  'project.settings': '项目设置',
  'project.archive': '归档项目',
  'project.restore': '恢复项目',
  'project.delete': '删除项目',
  'project.transfer': '转移私有空间',
  'member.read': '查看成员',
  'member.manage': '管理成员',
  'member.leave': '退出项目',
  // 场景 / 场景集「加入项目」(M2a S7.2):有冲突时转项目管理员裁决
  'promotion.request': '发起内容加入申请',
  'promotion.approve': '批准内容加入申请',
  'promotion.reject': '驳回内容加入申请',
  'token.read': '查看项目令牌',
  'token.manage': '管理项目令牌',
  'token.revoke': '吊销项目令牌',
  'token.hold': '接任令牌负责人',
  'token.holder.decline': '辞去令牌负责人',
  'credential.read': '查看项目凭证',
  'credential.manage': '管理项目凭证',
  'carry.read': '查看 Carry',
  'carry.write': '修改 Carry',
  'carry.batch.manage': '批量管理 Carry',
  'exec_config.manage': '管理执行配置',
  'content.create': '新建内容',
  'content.write': '编辑内容',
  'content.delete': '删除内容',
  'content.publish': '发布到公共库',
  'content.unpublish': '从公共库下架',
  'content.transfer': '转移公共内容的维护者',
  execute: '执行',
  'execution.cancel': '取消执行',
  'execution.delete': '删除执行',
  'integration.create': '新建集成任务',
  'integration.manage': '管理集成任务',
  'integration.unbind': '解绑集成任务的令牌',
  'integration.subscribe': '订阅集成任务',
  'integration.subscription.manage': '管理集成订阅',
  'public.govern': '公共库治理',
}

export function behaviorLabel(key: string): string {
  return BEHAVIOR_LABEL[key] ?? key
}

/** 行为键 → 族(方案 §3.4 表的「族」列;按键的第一段归,execute 自己一族) */
const BEHAVIOR_FAMILY: Record<string, string> = {
  project: '容器', member: '授权', promotion: '授权', token: '秘密', credential: '秘密',
  carry: '配置', exec_config: '配置', content: '内容', execute: '执行', execution: '执行',
  integration: '集成', public: '平台',
}

export function behaviorFamily(key: string): string {
  const domain = key.split('.')[0] || key
  return BEHAVIOR_FAMILY[domain] ?? domain
}

export interface BehaviorGroup {
  family: string
  rows: RefBehavior[]
}

/** 表 C 按族分组:族顺序跟首现顺序(= 方案 §3.4 表的顺序),族内跟参照给的顺序。 */
export function groupBehaviors(table: RefBehavior[]): BehaviorGroup[] {
  const groups = new Map<string, RefBehavior[]>()
  for (const row of table) {
    const family = behaviorFamily(row.key)
    const bucket = groups.get(family)
    if (bucket) bucket.push(row)
    else groups.set(family, [row])
  }
  return [...groups.entries()].map(([family, rows]) => ({ family, rows }))
}

/** 生命周期档 → 这件事在项目的哪些状态下可做 */
export const LIFE_LABEL: Record<string, string> = {
  read: '始终',
  expand: '仅进行中',
  shrink: '进行中与归档后',
  only_active: '仅进行中',
  only_archived: '仅归档后',
  active_and_archived: '进行中与归档后',
}

export function lifeLabel(life: string): string {
  return LIFE_LABEL[life] ?? life
}

// ── 主体矩阵 ───────────────────────────────────────────────────────

export const VERDICT_LABEL: Record<RefVerdict, string> = {
  yes: '能做',
  row: '看行',
  platform: '另需平台能力',
  no: '不能',
}

export const VERDICT_TITLE: Record<RefVerdict, string> = {
  yes: '直接命中表 C 的条件',
  row: '资格落在行上:由行级授权条件决定,行上的按钮读行能力位',
  platform: '这一列的主体差的是平台能力;持相应平台能力的同一主体能做',
  no: '与这一格的任何条件都不命中',
}

/** 列名:私有空间的「属主」、普通项目的成员角色;公共库两列没有项目关系,
 *  写求值时代进去的平台角色。 */
export function columnLabel(col: RefColumn): string {
  if (col.owner) return '属主'
  if (col.role) return projectRoleLabel(col.role)
  return platformRoleLabel(col.platformRole)
}

/** 列的说明:这一列代进去求值的主体形态。 */
export function columnTitle(col: RefColumn): string {
  const platform = `平台角色:${platformRoleLabel(col.platformRole)}`
  if (col.owner) return `${platform};私有空间的属主`
  if (col.role) return `${platform};项目角色:${projectRoleLabel(col.role)}`
  return `${platform};与公共库没有项目关系`
}

/** 矩阵格的文案。矩阵按「不计生命周期,谁能做」回答;格说能做而这件事只在
 *  归档之后可做的(今天只有恢复项目),把「归档后」带在格上,免得在进行中的
 *  项目里读成现在就能做。 */
export function verdictText(verdict: RefVerdict | undefined, row: RefBehavior): string {
  if (verdict === 'yes' && row.life === 'only_archived') return '能做(归档后)'
  return verdict ? VERDICT_LABEL[verdict] : '—'
}

export function verdictTitle(verdict: RefVerdict | undefined): string {
  return verdict ? VERDICT_TITLE[verdict] : ''
}

/** 合取项的人话:表 A 的能力名给「能力名(谁持有)」,其余查后端下发的词表。 */
export function termText(term: string, vocabulary: Record<string, string>): string {
  const cap = CAPABILITY_TEXT[term]
  return cap ? `${term}(${cap.holder})` : (vocabulary[term] ?? term)
}

/** 表 C 一格的人话:备选项之间「或」,备选项之内「且」;空格是「—」。 */
export function cellText(cell: RefCell | undefined, vocabulary: Record<string, string>): string {
  const alternatives = cell?.alternatives ?? []
  if (!alternatives.length) return '—'
  return alternatives
    .map((alt) => alt.map((t) => termText(t, vocabulary)).join(' 且 '))
    .join(';或 ')
}

// ── 开关 ───────────────────────────────────────────────────────────

/** 能力开关是三值的:不适用 = 这类容器没有这个面 */
export function switchLabel(on: boolean | null): string {
  return on === null ? '不适用' : (on ? '开' : '关')
}

// 行能力位的对象类型。与容器能力同名的(场景 / 场景集 / 集成模板 / 项目
// 令牌 / 账户组合 / 执行)沿用 capabilityText 的叫法,不另写第二份
const ROW_OBJECT_LABEL: Record<string, string> = {
  promotion: '内容加入申请',
  join_request: '成员加入申请',
  project_credential: '项目凭证',
  exec_config: '执行配置',
}

export function rowObjectLabel(objectType: string): string {
  return ROW_OBJECT_LABEL[objectType] ?? containerCapabilityLabel(objectType)
}

export const ROW_FEATURE_LABEL: Record<string, string> = {
  edit: '编辑', schemes: '方案设计', run: '运行', export: '导出',
  exportByScheme: '按方案导出', copy: '复制',
  share: '分享', promote: '引入到项目', publish: '发布', unpublish: '下架',
  transfer: '转移维护者', delete: '删除',
  unbind: '解绑令牌', subscribe: '订阅', fork: '复制引用',
  platformize: '设为平台模板', pause: '暂停', unsubscribe: '退订', resume: '启动',
  renew: '续期', regenerate: '重新生成', rescope: '改范围', setCallback: '设回调地址',
  rotateSecret: '轮换签名密钥', setAdhoc: '临时调用授权', rebind: '换绑负责人', revoke: '吊销',
  accept: '确认接任', decline: '辞任',
  approve: '批准', reject: '驳回', withdraw: '撤回',
  setDefault: '设为默认', probe: '拨测',
  cancel: '取消', rerun: '重跑',
}

/** 「项目令牌·吊销」 */
export function rowFeatureText(objectType: string, feature: string): string {
  return `${rowObjectLabel(objectType)}·${ROW_FEATURE_LABEL[feature] ?? feature}`
}

// ── 行能力参照(全对象类型 × 七种主体形态) ──────────────────────────

export const ROW_VERDICT_LABEL: Record<RefRowVerdict, string> = {
  yes: '能做',
  cond: '看条件',
  no: '不能',
}

/** 行能力矩阵的一列短标签(容器简写 · 主体角色) */
export function rowColumnLabel(col: RefRowColumn): string {
  const prefix = col.kind === 'private' ? '私有' : col.kind === 'normal' ? '普通' : '公共'
  if (col.owner) return `${prefix}·属主`
  if (col.maintainer) return `${prefix}·维护者`
  if (col.role) return `${prefix}·${projectRoleLabel(col.role)}`
  return `${prefix}·${platformRoleLabel(col.platformRole)}`
}

export function rowColumnTitle(col: RefRowColumn): string {
  const kind = authzKindLabel(col.kind)
  const platform = `平台角色:${platformRoleLabel(col.platformRole)}`
  if (col.owner) return `${kind} · 空间属主(${platform})`
  if (col.maintainer) return `${kind} · 当前行的维护者(${platform})`
  if (col.role) return `${kind} · ${projectRoleLabel(col.role)}(${platform})`
  return `${kind} · ${platformRoleLabel(col.platformRole)}(非维护者)`
}

export function rowVerdictText(v: RefRowVerdict | undefined): string {
  return v ? ROW_VERDICT_LABEL[v] : '—'
}

export function rowConditionSummary(
  bit: RefRowBit,
  factLabels: Record<string, string>,
): string {
  return bit.conditions.map((k) => factLabels[k] ?? k).join('；')
}

// ── 画像上的枚举 ───────────────────────────────────────────────────

export const TOKEN_STATUS_LABEL: Record<string, string> = {
  active: '有效', expired: '已到期', invalidated: '已失效', revoked: '已吊销',
}

export const PROJECT_STATUS_LABEL: Record<string, string> = {
  active: '进行中', archived: '已归档', deleting: '删除中', delete_failed: '删除失败',
}

export const JOIN_MODE_LABEL: Record<string, string> = {
  apply: '需申请', direct: '可直接加入',
}

export const PROMOTION_KIND_LABEL: Record<string, string> = {
  scenario: '场景', suite: '场景集',
}

/** 平台能力的人话标签(CAPABILITY_TEXT);认不出的回落原键 */
export function capabilityLabel(cap: string): string {
  return CAPABILITY_TEXT[cap]?.label ?? cap
}
