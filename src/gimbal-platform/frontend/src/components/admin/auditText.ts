// auditText.ts — 审计面板可读文本(可读性收口):
// * 动作:后端 AUDIT_ACTIONS 全键的中文标签表(unknown 回落原键);
// * 对象:resource_name 快照优先(后端写审计时随 detail 落库,资源删了
//   仍可读),老记录按类型回落 detail 里的名称字段,再回落 type:id;
// * 详情:按动作渲染中文模板,原始 JSON 由组件收进展开区。
import type { AuditLogRow } from '@/api/admin'
import { platformRoleLabel } from '@/utils/platformRole'
import { projectRoleLabel } from '@/utils/projectRole'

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
  // 改造计划 S00 旧写入观测(台账 §3.193):方案 建 / 改 / 删每次成功写入一行,
  // 严格同事务;来源与三个绑定标记的前后值在详情里
  'scheme.create': '新建运行方案',
  'scheme.update': '修改运行方案',
  'scheme.delete': '删除运行方案',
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
  // 授权体系切片 2e(方案 §6.3):敏感写补审计 —— 此前零审计的六面
  'exec_config.write': '执行配置变更',
  'credential.probe': '凭证拨测',
  'execution.delete': '删除执行',
  'execution.rerun': '重跑执行',
  'execution.cancel': '取消执行',
  'adaptation.submit': '提交适配',
  // 授权体系第 3 期(行为稿 §8.4「访问留痕」):查看他人的授权画像
  'authz.profile.read': '查看授权画像',
  // 公共内容的维护者转移(场景 / 场景集 / 报告定义 / 集成模板)
  'content.transfer': '转移维护者',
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
  exec_config: '执行配置',
  credential: '凭证',
  execution: '执行',
  authz: '授权',
  content: '公共内容',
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
  auth_account: '凭证',
  account_combo: '账户组合',
  exec_config: '执行配置',
  execution: '执行',
  integration: '集成任务',
  // 授权变更流水里的几类资源(授权体系第 3 期):此前回落成英文类型名
  access_token: '访问令牌',
  project: '项目',
  project_promotion: '加入申请',
  report_definition: '报告定义',
  // 用户授权画像里的私有空间行(后端投影:资源类型换成 private_space,
  // 不带名称与内容)
  private_space: '私有空间',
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

/** 对象列文本:有名称「类型「名」」,老记录回落 type:id(现状格式)。
 *  授权画像里的私有空间行只有「私有空间」—— 不带名称,也不带编号。 */
export function auditResourceText(row: AuditLogRow): string {
  const type = row.resourceType ?? ''
  const typeLabel = RESOURCE_TYPE_LABELS[type] ?? type
  if (type === 'private_space') return typeLabel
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

// ── 审计前值(授权体系切片 2e):各写点 changed / before 里字段的人话 ──

const TEMPLATE_FIELD_LABELS: Record<string, string> = {
  name: '名称', schemeId: '执行方案', triggerCron: '触发周期',
  resultPolicy: '结果策略', visibility: '可见性', targetSystem: '目标系统',
  clientRef: '客户引用', callbackPath: '回调路径',
}

const CREDENTIAL_FIELD_LABELS: Record<string, string> = {
  system: '系统', env_id: '环境', token_type: '令牌类型', expires_in: '有效期',
}

const EXEC_CONFIG_FIELD_LABELS: Record<string, string> = {
  name: '名称', systems: '系统配置', description: '说明', tags: '标签',
}

const EXECUTION_SOURCE_LABELS: Record<string, string> = {
  scenario: '场景', suite: '套件编排', ad_hoc: '临时调用',
  integration_subscription: '集成任务',
}

/** 执行在详情列里的对象:场景来源写场景 id,其余来源写名称。 */
function executionTarget(d: Record<string, unknown>): string {
  const source = s(d.source_type)
  if (source === 'scenario') return `场景「${s(d.scenario_id)}」`
  return EXECUTION_SOURCE_LABELS[source] ?? (source || '未知来源')
}

function labeled(fields: unknown[], labels: Record<string, string>): string {
  return listOf(fields).map((f) => labels[String(f)] ?? String(f)).join('、')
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

type Show = (v: unknown) => string

function show(v: unknown): string {
  if (v === null || v === undefined || v === '') return '（空）'
  return typeof v === 'object' ? JSON.stringify(v) : String(v)
}

const ref: Show = (v) => (v == null ? '（未设）' : `#${String(v)}`)

/** 运行方案写入观测(改造计划 S00)的来源接口与三个绑定标记的中文名。 */
const SCHEME_WRITE_SOURCE_LABELS: Record<string, string> = {
  create: '旧创建接口', legacy_put: '整稿保存', edit: '新编辑命令', delete: '删除',
  repair: '修复命令', import_copy: '导入复制',
}
const SCHEME_WRITE_FLAG_LABELS: Record<string, string> = {
  hasPin: '固定执行配置', hasCombo: '直绑组合', hasBindings: '服务绑定',
}
function flagRow(v: unknown): Record<string, boolean> | null {
  return v !== null && typeof v === 'object' && !Array.isArray(v)
    ? (v as Record<string, boolean>) : null
}
const have = (v: unknown): string => (v ? '有' : '无')

/** 名称这类带引号的「前 → 后」;没有前值时只说改成了什么。 */
function renamed(from: unknown, to: unknown): string {
  return from === undefined ? `改为「${show(to)}」` : `「${show(from)}」→「${show(to)}」`
}

const projectName: Show = (v) => projectRoleLabel(typeof v === 'string' ? v : null)

/** 「前 → 后」。前值是 undefined(切片 2e 之前的老记录)时只说改成了什么,
 *  不编造前值(与 user.role_change 的老记录同一条规矩)。 */
function changed(from: unknown, to: unknown, render: Show = show): string {
  return from === undefined ? `改为 ${render(to)}` : `${render(from)} → ${render(to)}`
}

/** 成员 / 执行方案这类列表改了什么:条数变了说条数,否则说「已替换」。 */
function listChanged(from: unknown, to: unknown): string {
  const a = Array.isArray(from) ? from.length : null
  const b = Array.isArray(to) ? to.length : null
  return a !== null && a !== b ? `${a} 条 → ${b} 条` : `已替换(${b ?? 0} 条)`
}

/** 长文本(项目简介、组合说明)在详情列里截断;全文在展开的原始 JSON 里。 */
function clip(v: unknown, max = 40): string {
  const text = s(v)
  return text.length > max ? `${text.slice(0, max)}…` : text || '（空）'
}

function listOf(v: unknown): unknown[] {
  return Array.isArray(v) ? v : []
}

/** 「用户 #id(名字)」:名字没有就只有编号。 */
function userRef(id: unknown, name?: unknown): string {
  const label = s(name)
  return `用户 #${String(id ?? '')}${label ? `（${label}）` : ''}`
}

/** 授权画像里的私有空间行:后端只给「私有空间」与转移的前后两位,名称与
 *  内容不进画像(行为稿 §8.4)—— 这里也只说发生了什么。 */
function privateSpaceDetail(action: string, d: Record<string, unknown>): string {
  switch (action) {
    case 'project.created': return '新建私有空间'
    case 'project.patched': return '修改私有空间（名称与简介不在画像里展示）'
    case 'project.settings_patched': return '修改私有空间设置'
    case 'project.archived': return '归档私有空间'
    case 'project.restored': return '恢复私有空间'
    case 'project.default_switched': return '切换默认私有空间'
    case 'project.delete_started': return '发起删除私有空间'
    case 'project.deleted': return '私有空间已删除'
    case 'project.transferred':
      return `私有空间从 ${userRef(d.fromUserId)} 转给 ${userRef(d.toUserId, d.toUserName)}`
    default: return '—'
  }
}

/** 详情列:按动作渲染中文一句话;认不出的动作回落 k=v 紧凑串。 */
export function describeAuditDetail(row: AuditLogRow): string {
  const d = row.detail ?? {}
  const rid = row.resourceId ?? ''
  if (row.resourceType === 'private_space') return privateSpaceDetail(row.action, d)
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
      const before = d.before
      const was = before && typeof before === 'object' && !Array.isArray(before)
        ? Object.entries(before)
            .map(([k, v]) => `${TEMPLATE_FIELD_LABELS[k] ?? k} ${show(v)}`)
            .join('、')
        : ''
      return `经令牌「${s(d.token_name) || rid}」${fn}集成任务${name}（${inboundIdentity(d)}）`
        + (was ? `；改前：${was}` : '')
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
    // ── 项目与成员(切片 2e 起带前值;老记录只说改成了什么)──────
    case 'project.patched': {
      const name = auditResourceName(row) || rid
      const parts: string[] = []
      if ('name' in d) parts.push(`名称${renamed(d.name_from, d.name)}`)
      if ('description' in d) parts.push(`简介改为「${clip(d.description)}」`)
      return parts.length ? `修改项目「${name}」：${parts.join('；')}` : `修改项目「${name}」`
    }
    case 'project.settings_patched': {
      const parts: string[] = []
      if ('defaultEnvironmentId' in d) {
        parts.push(`默认环境 ${changed(
          d.defaultEnvironmentId_from, d.defaultEnvironmentId, ref)}`)
      }
      if ('joinMode' in d) {
        parts.push(`加入方式 ${d.joinMode === 'direct' ? '可直接加入' : '需申请'}`)
      }
      return parts.join('；') || '—'
    }
    case 'project.member_added': {
      const via = d.via === 'join_request' ? '（经加入申请批准）'
        : d.via === 'join' ? '（本人直接加入）' : ''
      return `把用户 #${String(d.userId ?? '')} 添加为${projectRoleLabel(s(d.role))}${via}`
    }
    case 'project.member_role_changed':
      return `把用户 #${String(d.userId ?? '')} 的项目角色 ${
        changed(d.role_from, d.role, projectName)}`
    case 'project.member_removed':
      return `移除用户 #${String(d.userId ?? '')}${
        d.via === 'leave' ? '（本人自助退出）' : ''}`
    // 私有空间转移(审计页的全量行):一句话说清从谁转给谁;空间里的内容
    // 数量、解绑的令牌等在展开的原始 JSON 里
    case 'project.transferred': {
      // 这一行没有名称快照:空间名在 detail.name
      const name = auditResourceName(row) || s(d.name) || rid
      return `私有空间「${name}」从 ${userRef(d.fromUserId)} 转给 ${
        userRef(d.toUserId, d.toUserName)}`
    }
    // ── 项目凭证:建 / 改 / 换默认 / 删;口令只说「改密码」──────
    case 'project.credential.write': {
      const who = `凭证「${s(d.username) || `#${String(d.credentialId ?? '')}`}」`
      const op = s(d.op)
      if (op === 'create') return `新建项目${who}（${s(d.system)}）`
      if (op === 'delete') return `删除项目${who}（${s(d.system)}）`
      if (op === 'default') {
        return `把项目${who}设为默认${
          d.default_from != null ? `（原默认凭证 #${String(d.default_from)}）` : ''}`
      }
      const before = (d.before ?? {}) as Record<string, unknown>
      const after = (d.after ?? {}) as Record<string, unknown>
      const parts = listOf(d.changed).map((f) => {
        const field = String(f)
        if (field === 'password') return '改密码'
        if (field === 'account_fields') return '改账户字段'
        if (field === 'is_default') return '设为默认'
        return `${CREDENTIAL_FIELD_LABELS[field] ?? field} ${changed(before[field], after[field])}`
      })
      return `修改项目${who}：${parts.join('；') || '—'}`
    }
    // ── 运行方案写入观测(改造计划 S00;台账 §3.193):来源 + 三个绑定标记的前后值 ──
    case 'scheme.create':
    case 'scheme.update':
    case 'scheme.delete': {
      const source = SCHEME_WRITE_SOURCE_LABELS[s(d.source)] ?? (s(d.source) || '未知来源')
      const b = flagRow(d.before)
      const a = flagRow(d.after)
      const parts = (['hasPin', 'hasCombo', 'hasBindings'] as const).map((k) => {
        const label = SCHEME_WRITE_FLAG_LABELS[k]
        // 新建没有前值、删除没有后值:只说有的那一头(不编造「—」)
        if (b && a) return `${label} ${have(b[k])} → ${have(a[k])}`
        if (a) return `${label} ${have(a[k])}`
        if (b) return `${label} 删前 ${have(b[k])}`
        return `${label} 未知`
      })
      return `来源：${source}；${parts.join('；')}`
    }
    // ── 账户组合 ──────────────────────────────────────────────
    case 'account_combo.create':
      return `新建账户组合「${auditResourceName(row) || rid}」`
    case 'account_combo.delete':
      return `删除账户组合「${auditResourceName(row) || rid}」`
    case 'account_combo.set_default':
      return `把账户组合「${auditResourceName(row) || rid}」设为默认`
    case 'account_combo.update': {
      const name = auditResourceName(row) || rid
      const parts: string[] = []
      if ('name' in d) parts.push(`名称${renamed(d.name_from, d.name)}`)
      if ('description' in d) parts.push(`说明「${clip(d.description)}」`)
      if ('entries' in d) parts.push(`条目 ${listChanged(d.entries_from, d.entries)}`)
      parts.push(`版本 ${num(d.revision_from)} → ${num(d.revision)}`)
      return `修改账户组合「${name}」：${parts.join('；')}`
    }
    // ── 敏感写补审计(切片 2e):只记坐标与改动面,载荷值不进审计行 ──
    case 'exec_config.write': {
      const name = auditResourceName(row) || rid
      const what = `${d.scope === 'project' ? `项目 #${String(d.project_id ?? '')} ` : '个人 '}执行配置「${name}」`
      const op = s(d.op)
      if (op === 'create') return `新建${what}`
      if (op === 'delete') return `删除${what}`
      if (op === 'copy') {
        return `复制${what}（源「${s(d.source_name) || `#${String(d.source_id ?? '')}`}」）`
      }
      if (op === 'set_default') {
        return `把${what}设为默认${
          d.default_from != null ? `（原默认配置 #${String(d.default_from)}）` : ''}`
      }
      const touched = listOf(d.changed)
      const parts: string[] = []
      if (touched.includes('name')) parts.push(`名称${renamed(d.name_from, name)}`)
      parts.push(`版本 ${num(d.revision_from)} → ${num(d.revision)}（${labeled(touched, EXEC_CONFIG_FIELD_LABELS)}）`)
      return `修改${what}：${parts.join('；')}`
    }
    case 'credential.probe': {
      const where = d.pool === 'project' ? `项目 #${String(d.project_id ?? '')} ` : '个人池 '
      const outcome = d.ok
        ? `成功${d.status_code != null ? `（${String(d.status_code)}）` : ''}`
        : '失败'
      return `拨测${where}凭证「${auditResourceName(row) || rid}」（${s(d.system)} × 环境${ref(d.env_id)}）：${outcome}`
    }
    case 'execution.delete':
      return `删除执行 #${rid}（${executionTarget(d)}；状态 ${s(d.status)}）`
    case 'execution.rerun':
      return `从执行 #${rid} 重跑出执行 #${String(d.rerun_as ?? '')}（${executionTarget(d)}）`
    case 'execution.cancel':
      return `取消执行 #${rid}（${executionTarget(d)}；取消时 ${s(d.status_at_cancel)}）`
    case 'adaptation.submit': {
      const how = d.save_mode === 'copy'
        ? `存为副本「${s(d.copy_scenario_id)}」` : '直接保存'
      return `场景「${rid}」从 ${s(d.from)} 适配到 ${s(d.to)}（${how}；${num(d.ops)} 步方案）`
    }
    // 授权体系第 3 期:查看他人授权画像的留痕(资源 = 被查看的用户)
    case 'authz.profile.read':
      return `查看「${s(d.username) || auditResourceName(row) || rid}」的授权画像（当时是${roleLabel(d.role)}）`
    case 'content.transfer': {
      const what = auditResourceText(row)
      const from = d.fromUserId != null ? `用户 #${String(d.fromUserId)}` : '无'
      const to = d.toUserId != null ? `用户 #${String(d.toUserId)}` : '?'
      return `转移${what}的维护者：${from} → ${to}`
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
