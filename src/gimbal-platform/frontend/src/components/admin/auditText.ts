// auditText.ts — 审计面板可读文本(可读性收口):
// * 动作:后端 AUDIT_ACTIONS 全键的中文标签表(unknown 回落原键);
// * 对象:resource_name 快照优先(后端写审计时随 detail 落库,资源删了
//   仍可读),老记录按类型回落 detail 里的名称字段,再回落 type:id;
// * 详情:按动作渲染中文模板,原始 JSON 由组件收进展开区。
import type { AuditLogRow } from '@/api/admin'
import { platformRoleLabel } from '@/utils/platformRole'

/** 审计动作中文标签;键集 = 后端 services/audit.py AUDIT_ACTIONS。 */
export const AUDIT_ACTION_LABELS: Record<string, string> = {
  'user.create': '新建用户',
  'user.role_change': '人事变更',
  'user.delete': '删除用户',
  'user.reset_password': '重置密码',
  'announcement.publish': '发布公告',
  'carry.write': 'carry 写入',
  'adaptation.op.apply': '应用适配单',
  'adaptation.batch.rollback': '回滚适配批次',
  'alias.write': '别名变更',
  // I4(集成线 v2 §3.2):外部目录只读标记 admin 写
  'external_endpoint.query_safe': '只读标记变更(已退役:b3/C4 外部接口登记下线,历史审计只读)',
  // admin 越属主的历史动作(W3 起随旁路消亡,只余旧行);称谓按 D11:
  // 平台 admin = 技术运营
  'share.admin_revoke': '技术运营撤销分享',
  'suite.admin_unpublish': '下架公共套件',
  // admin-only 平台凭证写 + admin 越属主的
  // 删除/可见性变更(属主自操作不记,与 admin_unpublish 同口径)
  'integration.credential.write': '平台凭证变更',
  'scenario.admin_delete': '技术运营删除场景',
  'scenario.admin_publish': '技术运营发布场景',
  'scenario.admin_unpublish': '技术运营下架场景',
  'suite.admin_delete': '技术运营删除套件',
  'suite.admin_publish': '技术运营发布套件',
  // 词表外存量动作:suites fork 落审计(实现评审后已登记进 AUDIT_ACTIONS)
  'suite.owner_fork': '复制私有套件',
  'suite.public_fork': '复制公共套件',
  // 入站身份(webhook 设计 v3 P1)+ 入站发起的操作(收尾评审 G4)
  'token.create': '签发访问令牌',
  'token.renew': '令牌续期',
  'token.regenerate': '令牌重新生成',
  'token.revoke': '令牌吊销',
  'token.invalidate': '令牌失效(改密/停用/超级管理员)',
  'token.scope.write': '令牌范围变更',
  'token.callback.write': '令牌回调地址变更',
  'token.callback_secret.rotate': '令牌签名密钥轮换',
  'token.task.unbind': '任务解绑令牌',
  'integration.task.dispose': '删除用户的任务处置',
  'inbound.run': '经令牌发起执行',
  'inbound.denied': '令牌请求被拒',
  'inbound.task.write': '经令牌变更集成任务',
  // 回调投递人工干预()
  'webhook.redeliver': '人工补发回调',
  // authz W9-3 环境 / M2a S8 项目凭证与项目令牌 / 明文回显护栏 /
  // M2a S7.2 加入审批裁决 / M2 账户组合 / §20.3 方案修复
  'environment.write': '环境变更',
  'project.credential.write': '项目凭证变更',
  'project.token.write': '项目令牌变更',
  'auth.secret.read': '读取明文凭证',
  'promotion.approve': '批准加入申请',
  'promotion.reject': '驳回加入申请',
  'account_combo.create': '新建账户组合',
  'account_combo.update': '修改账户组合',
  'account_combo.set_default': '账户组合设默认',
  'account_combo.delete': '删除账户组合',
  'scheme.repair.rebind_combo': '方案修复:重绑组合',
  'scheme.repair.confirm_no_combo': '方案修复:确认无组合',
  // UPC §13.1 项目生命周期
  'project.archived': '归档项目',
  'project.restored': '恢复项目',
  'project.default_switched': '切换默认私有空间',
  'project.transferred': '转移私有空间',
  // 审计与通知词表(实现评审 E.5):以下动作后端早已发射,词表与前端
  // 标签此前都缺 —— 前后端对账由 __tests__/auditText.test.ts 把守
  'project.created': '新建项目',
  'project.patched': '修改项目',
  'project.settings_patched': '修改项目设置',
  'project.member_added': '添加成员',
  'project.member_role_changed': '成员改角色',
  'project.member_removed': '移除成员',
  // 私有空间与协作项目补全 · 切片 3:加入申请的裁决(批准与本人直接加入都记
  // project.member_added)
  'project.join_request_rejected': '驳回加入申请',
  'project.delete_started': '发起删除项目',
  'project.disposal': '删除管线步骤',
  'project.deleted': '项目已删除',
  'service_registry.write': '服务注册表变更',
  'deployment.write': '部署地址变更',
  'suite.project_fork': '复制项目套件',
  'token.dispose': '处置访问令牌',
  'integration.manual_disposition': '集成执行人工处置',
  'integration.unknown_outcome_auto_closed': '未知结果自动收口',
  'integration.subscription_reconciled': '订阅状态纠正',
  'share_ref.retire': '引用转副本(一次性升级)',
}

export function auditActionLabel(action: string): string {
  return AUDIT_ACTION_LABELS[action] ?? action
}

/** 动作词表的域(键第一段)→ 中文组名;未知域回落原段名。 */
const ACTION_DOMAIN_LABELS: Record<string, string> = {
  user: '用户',
  announcement: '公告',
  carry: 'carry',
  adaptation: '适配',
  alias: '别名',
  external_endpoint: '外部接口',
  share: '分享引用',
  suite: '套件',
  scenario: '场景',
  integration: '集成',
  inbound: '入站调用',
  webhook: '回调投递',
  token: '访问令牌',
  environment: '环境',
  project: '项目',
  auth: '认证凭证',
  promotion: '加入审批',
  account_combo: '账户组合',
  scheme: '运行方案',
  deployment: '部署',
  service_registry: '服务注册表',
  share_ref: '引用分享',
}

export interface AuditActionGroup {
  domain: string
  label: string
  items: string[]
}

/** 动作词表按域分组(筛选下拉的 optgroup 用):词表多少条都只占一行的
 * 关键 —— 域内顺序跟词表,域顺序跟首现顺序,不做字母序魔法。 */
export function auditActionGroups(actions: string[]): AuditActionGroup[] {
  const groups = new Map<string, string[]>()
  for (const a of actions) {
    const domain = a.split('.')[0] || a
    const bucket = groups.get(domain)
    if (bucket) bucket.push(a)
    else groups.set(domain, [a])
  }
  return [...groups.entries()].map(([domain, items]) => ({
    domain,
    label: ACTION_DOMAIN_LABELS[domain] ?? domain,
    items,
  }))
}

const RESOURCE_TYPE_LABELS: Record<string, string> = {
  user: '用户',
  announcement: '公告',
  carry: 'carry 配置',
  alias: '别名',
  external_endpoint: '外部接口(已退役)',
  scenario: '场景',
  suite: '套件',
  adaptation_op: '适配单',
  adaptation_batch: '适配批次',
  integration_credential: '平台凭证',
}

// resource_name 快照上线前的老记录:各类型 detail 里可当名称用的字段
const LEGACY_NAME_KEYS: Record<string, readonly string[]> = {
  user: ['username'],
  announcement: ['title'],
  suite: ['name'],
}

function asName(v: unknown): string | null {
  return typeof v === 'string' && v.trim() ? v : null
}

/** 对象列的名称解析:快照 → 老记录类型字段;无名称返回 null。 */
export function auditResourceName(row: AuditLogRow): string | null {
  const type = row.resourceType ?? ''
  let name = asName(row.detail?.resource_name)
  if (!name) {
    for (const k of LEGACY_NAME_KEYS[type] ?? []) {
      name = asName(row.detail?.[k])
      if (name) break
    }
  }
  // alias/carry 的 resource_id 本身就是别名/服务名,直接当名称
  if (!name && (type === 'alias' || type === 'carry')) {
    name = asName(row.resourceId)
  }
  return name
}

/** 对象列文本:有名称「类型「名」」,老记录回落 type:id(现状格式)。 */
export function auditResourceText(row: AuditLogRow): string {
  const type = row.resourceType ?? ''
  const typeLabel = RESOURCE_TYPE_LABELS[type] ?? type
  const name = auditResourceName(row)
  if (name) return `${typeLabel}「${name}」`
  if (type || row.resourceId) {
    return `${type}${type && row.resourceId ? ':' : ''}${row.resourceId ?? ''}`
  }
  return '—'
}

// ── 详情模板 ────────────────────────────────────────────────────────
// 角色文案走单点 utils/platformRole.ts(D11 称谓统一):现行的三级角色与
// 审计旧行里的历史值 member 都认得,其余回落原始串

const DISPOSAL_LABELS: Record<string, string> = {
  publicize: '资源转为公共',
  transfer: '资源转让他人',
  purge: '资源彻底清除',
}

const ALIAS_FN_LABELS: Record<string, string> = {
  create: '登记',
  patch: '修改',
  delete: '删除',
}

const INBOUND_TASK_FN_LABELS: Record<string, string> = {
  create: '注册',
  patch: '修改',
  delete: '删除',
  run: '触发',
}

/** 入站操作的身份后缀(authz C1:平台模式退役,恒个人)。 */
function inboundIdentity(d: Record<string, unknown>): string {
  return '个人模式'
}

function s(v: unknown): string {
  return typeof v === 'string' && v ? v : ''
}

function roleLabel(v: unknown): string {
  return typeof v === 'string' ? (platformRoleLabel(v) || v) : '未知'
}

function onOff(v: unknown): string {
  return v ? '启用' : '停用'
}

function num(v: unknown): string {
  return typeof v === 'number' ? String(v) : '0'
}

/** 详情列:按动作渲染中文一句话;认不出的动作回落 k=v 紧凑串。 */
export function describeAuditDetail(row: AuditLogRow): string {
  const d = row.detail ?? {}
  const rid = row.resourceId ?? ''
  switch (row.action) {
    case 'user.create':
      return `新建用户「${s(d.username) || rid}」，初始角色 ${roleLabel(d.role)}`
    case 'user.role_change': {
      const who = s(d.username) || rid
      const changed: unknown[] = Array.isArray(d.changed) ? d.changed : []
      const parts: string[] = []
      if (changed.includes('role')) {
        parts.push(d.role_from !== undefined
          ? `角色从 ${roleLabel(d.role_from)} 改为 ${roleLabel(d.role)}`
          : `角色改为 ${roleLabel(d.role)}`)
      }
      if (changed.includes('is_active')) {
        parts.push(d.is_active_from !== undefined
          ? `状态从 ${onOff(d.is_active_from)} 改为 ${onOff(d.is_active)}`
          : `状态${onOff(d.is_active)}`)
      }
      if (changed.includes('display_name')) parts.push('修改显示名')
      if (changed.includes('new_password')) parts.push('设置新密码')
      if (!parts.length) return `变更「${who}」的人事属性`
      if (parts.length === 1 && changed.includes('role')) {
        return `把「${who}」的${parts[0]}`
      }
      return `变更「${who}」：${parts.join('；')}`
    }
    case 'user.reset_password':
      // 重置他人密码 = users.manage(表 A:仅超级管理员)
      return `${d.self ? '本人' : '超级管理员'}重置「${s(d.username) || rid}」的密码`
    case 'user.delete': {
      const who = s(d.username) || rid
      const disp = DISPOSAL_LABELS[s(d.disposal)] ?? s(d.disposal)
      const to = s(d.transfer_to_name)
      return `删除用户「${who}」（${disp}${to ? `，资源转给「${to}」` : ''}，涉及 ${num(d.scenarios)} 个场景）`
    }
    case 'announcement.publish':
      return `发布公告《${s(d.title) || '无标题'}》，送达 ${num(d.delivered)} 人`
    case 'carry.write':
      return s(d.service)
        ? `修改服务「${s(d.service)}」的 carry 绑定`
        : `修改 carry 默认配置（${(Array.isArray(d.keys) ? d.keys : []).join('、') || '无'}）`
    case 'adaptation.op.apply': {
      const t = s(d.op_type)
      return `应用适配单 #${rid}${t ? `（${t}）` : ''}，状态 ${s(d.status) || '未知'}`
    }
    case 'adaptation.batch.rollback':
      return `回滚适配批次 ${rid}，跳过 ${num(d.skipped)} 条`
    case 'alias.write':
      return `${ALIAS_FN_LABELS[s(d.fn)] ?? '变更'}别名「${rid}」`
    case 'external_endpoint.query_safe': {
      const ep = auditResourceName(row) || `${s(d.aliasName)}.${s(d.name)}` || rid
      return `${d.querySafe ? '标记' : '撤销'}外部接口「${ep}」只读(query_safe)`
    }
    case 'share.admin_revoke':
      return d.granteeUserId != null
        ? `技术运营撤销分享引用（被分享用户 #${String(d.granteeUserId)}）`
        : '技术运营撤销分享引用'
    case 'suite.admin_unpublish':
      return `下架公共套件「${s(d.name) || s(d.resource_name) || rid}」`
    case 'integration.credential.write': {
      const who = s(d.alias) || rid
      return s(d.fn) === 'delete'
        ? `删除平台凭证「${who}」`
        : `登记平台凭证「${who}」`
    }
    case 'scenario.admin_delete':
      return `技术运营删除场景「${s(d.name) || s(d.resource_name) || rid}」`
    case 'scenario.admin_publish':
      return `技术运营发布场景「${s(d.name) || s(d.resource_name) || rid}」`
    case 'scenario.admin_unpublish':
      return `技术运营下架场景「${s(d.name) || s(d.resource_name) || rid}」`
    case 'suite.admin_delete':
      return `技术运营删除套件「${s(d.name) || s(d.resource_name) || rid}」`
    case 'suite.admin_publish': {
      const cascaded = num(d.cascaded)
      return `技术运营发布套件「${s(d.name) || s(d.resource_name) || rid}」${Number(cascaded) > 0 ? `（连带公开 ${cascaded} 个成员场景）` : ''}`
    }
    case 'inbound.run': {
      const via = `经令牌「${s(d.token_name) || rid}」`
      const fn = s(d.fn)
      if (fn === 'cancel')
        return `${via}取消执行 #${String(d.execution ?? '')}（${inboundIdentity(d)}）`
      const target = fn === 'adhoc'
        ? `临时调用 ${(Array.isArray(d.endpoints) ? d.endpoints : []).join('、') || '—'}`
        : `场景「${s(d.scenario_name) || s(d.scenario_id)}」`
      return `${via}发起${target} → 执行 #${String(d.execution ?? '')}（${inboundIdentity(d)}）`
    }
    case 'inbound.task.write': {
      const fn = INBOUND_TASK_FN_LABELS[s(d.fn)] ?? '变更'
      const name = s(d.name) ? `「${s(d.name)}」` : `#${String(d.task ?? '')}`
      return `经令牌「${s(d.token_name) || rid}」${fn}集成任务${name}（${inboundIdentity(d)}）`
    }
    case 'inbound.denied':
      return `令牌请求被拒：${s(d.reason) || '未知原因'}${s(d.token_hint) ? `（令牌 ${s(d.token_hint)}）` : ''}`
    case 'token.task.unbind': {
      const name = s(d.resource_name) || `#${String(d.task ?? '')}`
      return `集成任务「${name}」解绑令牌 #${String(d.token ?? '')}`
    }
    case 'integration.task.dispose': {
      const name = s(d.resource_name) || `#${String(rid)}`
      return `删除用户:集成任务「${name}」处置为 ${s(d.disposal) || '?'}`
    }
    case 'webhook.redeliver': {
      // 0071 拆表:集成关联审计键 instance → subscription(旧键历史行
      // 保留识别)
      const target = d.execution != null ? `执行 #${String(d.execution)}`
        : d.subscription != null ? `集成订阅 #${String(d.subscription)}`
        : d.instance != null ? `集成实例 #${String(d.instance)}` : ''
      return `补发令牌「${rid}」的回调 ${s(d.event_type)}${target ? `（${target}）` : ''}：投递 #${String(d.delivery ?? '')} → 新投递 #${String(d.new_delivery ?? '')}`
    }
    case 'suite.owner_fork':
    case 'suite.public_fork': {
      const from = s(d.resource_name) || `#${rid}`
      const copy = s(d.name) || (d.copyId != null ? `#${String(d.copyId)}` : '新副本')
      return `复制套件「${from}」→「${copy}」`
    }
    default: {
      const kv = Object.entries(d)
        .filter(([k]) => k !== 'resource_name')
        .map(([k, v]) => `${k}=${typeof v === 'object' && v !== null ? JSON.stringify(v) : String(v)}`)
      return kv.join(' ') || '—'
    }
  }
}
