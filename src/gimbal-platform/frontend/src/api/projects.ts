/** M2a S1.4/S1.8:项目区管理面 API + 转移维护者/platformize。 */
import http from './http'

/** 项目角色:admin 项目管理员 / member 成员 / user 项目用户(M2b Q1,只读 + 执行) */
export type ProjectRole = 'admin' | 'member' | 'user'

/** 表 C 的项目级行为键 —— 与后端 app/authz/behaviors.py 的 39 键是同一份
 *  登记(授权体系切片 1g:effectivePermissions 从旧的 10 键投影切到表 C;
 *  第 1 期出口补两个收缩档键:promotion.reject、integration.unbind;私有
 *  空间与协作项目补全 · 切片 2 补 project.transfer;授权体系切片 2a 补
 *  member.leave —— 成员自助退出的上界)。
 *  写成联合类型:用了退役的旧键(如 project.member.manage)或键名写错,
 *  vue-tsc 编译期就红,不会静默读成 false。 */
export type ProjectBehavior =
  | 'project.read' | 'project.update' | 'project.settings' | 'project.archive'
  | 'project.restore' | 'project.delete' | 'project.transfer'
  | 'member.read' | 'member.manage' | 'member.leave'
  | 'promotion.request' | 'promotion.approve' | 'promotion.reject'
  | 'token.read' | 'token.manage' | 'token.revoke' | 'token.hold'
  | 'token.holder.decline'
  | 'credential.read' | 'credential.manage'
  | 'carry.read' | 'carry.write' | 'carry.batch.manage'
  | 'exec_config.manage'
  | 'content.create' | 'content.write' | 'content.delete' | 'content.publish'
  | 'content.unpublish' | 'content.transfer'
  | 'execute' | 'execution.cancel' | 'execution.delete'
  | 'integration.create' | 'integration.manage' | 'integration.unbind'
  | 'integration.subscribe'
  | 'integration.subscription.manage'
  | 'public.govern'

/** 项目级行为投影:后端恒下发全键集(已按生命周期冻结);测试桩可以只给
 *  关心的键。缺位一律按 false(只读)处理。 */
export type ProjectBehaviors = Partial<Record<ProjectBehavior, boolean>>

export interface ProjectOut {
  id: number
  name: string
  kind: string
  description: string
  memberCount: number
  myRole: string | null
  /** 项目标识(§13.2 服务端生成 UID;详情端点填) */
  uid?: string
  /** V1.2 概览属性区:创建时间/创建人 —— 仅详情端点填;createdBy 为
   *  显示名,平台哨兵已由后端归一为「平台」,空串 = 未知/未指定 */
  createdAt?: string | null
  createdBy?: string
  /** UPC §4:默认私有空间标记(仅 private;UPC M4 切片 11 消费) */
  isDefault?: boolean
  /** 生命周期(active / archived);「设为默认空间」等入口据此收起(归档空间
   *  不可为默认,端点 409) */
  status?: string
  /** 请求者在本项目有资格做的行为(表 C 的完整键集;与 context 的
   *  effectivePermissions 同源)—— 列表卡片上的入口据此显隐。旧的
   *  canManage / canWrite 两个合成位随授权体系切片 1g 退役:卡片菜单的
   *  每一项读自己那一个键(编辑 = project.update,成员管理 = member.manage,
   *  删除 = project.delete) */
  behaviors: ProjectBehaviors
  defaultEnvironmentId?: number | null
  /** 读面(S7.0):默认环境名 + 内容计数 —— 列表端点批量补齐;
   * pendingPromotions(待审批加入申请数)仅详情端点填 */
  defaultEnvironmentName?: string | null
  scenarioCount?: number
  suiteCount?: number
  taskCount?: number
  pendingPromotions?: number
  /** 加入方式(私有空间与协作项目补全 · 切片 3):只有普通项目有 —— 私有空间
   *  与公共库为 null。成员行上的是「别人怎么进来」,改它在设置页 */
  joinMode?: ProjectJoinMode | null
}

/** 加入方式:apply 需申请(默认)| direct 可直接加入(只读成员) */
export type ProjectJoinMode = 'apply' | 'direct'

/** 项目目录里给非成员的行(切片 3):进行中的普通项目对全体登录用户列出
 *  名称、描述、成员数 —— 列得出不等于进得去,详情与内容仍按成员关系拒绝,
 *  所以这一行没有 behaviors、内容计数与配置。键集与后端 ProjectCatalogEntry
 *  一一对应(后端测试断言完整键集合)。 */
export interface ProjectCatalogEntry {
  id: number
  name: string
  kind: string
  description: string
  status: string
  memberCount: number
  joinMode: ProjectJoinMode
  /** 目录行恒为 null:我不是成员 */
  myRole: null
}

/** 项目列表的两种行:我看得见内容的(成员行)+ 目录行(切片 3)。只要成员行
 *  的调用方走 listMemberProjects()。 */
export type ProjectListItem = ProjectOut | ProjectCatalogEntry

/** 成员行带 behaviors(后端恒下发全键集),目录行没有 —— 以此区分。 */
export function isProjectOut(p: ProjectListItem): p is ProjectOut {
  return 'behaviors' in p
}

/** 成员行的能力位(授权体系切片 2a,方案 §4.6「项目成员」):后端按表 D
 *  求值下发,面板据此渲染改角色下拉与移除、退出入口 —— 不再由前端拿
 *  canManage 一刀切。changeRole / remove = 请求者管得了成员(member.manage)
 *  且目标不是末位有效管理员;leave 只在本人的行上为真(任意成员可自助
 *  退出,末位有效管理员除外)。缺位一律按 false(只读)。 */
export interface MemberCapabilities {
  changeRole?: boolean
  remove?: boolean
  leave?: boolean
}

export interface ProjectMember {
  userId: number
  username: string
  displayName: string
  role: string
  addedAt?: string | null
  /** 成员在本项目的资产数(owner 归属聚合);
   *  add/patch 单行返回不带(默认 0),仅列表口径消费 */
  scenarioCount?: number
  suiteCount?: number
  capabilities?: MemberCapabilities
  /** 这一行的目标能被改成哪些角色(表 D:末位有效管理员只能保持现角色);
   *  管不了成员的请求者拿到空表。角色下拉只列它 */
  grantableRoles?: ProjectRole[]
  /** 行上的管理动作为什么被挡下(后端给的人话);能做、或与请求者无关时为空 */
  blockedReason?: string | null
}

/** 动线评审高#2:角色调整(降级/移除/停用)前的只读影响预览。
 *  效果键语义:令牌 = 负责人失格,暂不可用,须换绑;订阅 = 暂停
 *  (重新启用后本人可「启动」恢复)。空清单 = 无影响,直接确认即可。 */
export interface RoleImpact {
  userId: number
  tokens: { id: number; name: string; kind: string }[]
  subscriptions: number[]
  tokenEffect: string
  subscriptionEffect: string
}

/** 项目列表 = 我看得见内容的 + 项目目录(切片 3:我不是成员的、进行中的
 *  普通项目各一行目录行,排在成员行之后)。/auth/me、详情、context 不认目录行。 */
export function listProjects(): Promise<ProjectListItem[]> {
  return http.get<ProjectListItem[]>('/projects').then((r) => r.data)
}

/** 只要成员行:切换器、全局搜索、项目选择器这类「选一个我进得去的项目」的
 *  调用方用这个 —— 目录行点进去是 404。 */
export async function listMemberProjects(): Promise<ProjectOut[]> {
  return (await listProjects()).filter(isProjectOut)
}

/** 项目详情(S7.0):公共项目全员可读;普通项目非成员 404 */
export function getProject(id: number): Promise<ProjectOut> {
  return http.get<ProjectOut>(`/projects/${id}`).then((r) => r.data)
}

/** §9 ProjectContext(UPC M4 切片 10):ProjectLayout 的统一上下文入口。
 *  effectivePermissions = 表 C 的项目级行为投影(项目内动作的唯一出口;
 *  授权体系切片 1g 起键名即表 C 的键);capabilities = 容器能力矩阵;
 *  不返回秘密或全部对象级权限 —— 行上的按钮读行能力位。myRole 只用于
 *  展示与筛选文案,不拿来判权。可见性与列表同源:不可见统一 404 not_found
 *  (项目级失效的判定源之一,见 stores/project.ts)。 */
/** 新入口在本项目的开放状态(后端 ProjectEntriesOut;改造计划 S15)。不是授权,
 *  只决定界面走哪套规则、后端认不认新请求面:
 *  contractV2 = 新工作选择(新版交互契约 v2:跟随项目默认时完整换用 + 预检证据链);
 *  schemeBatch = 同场景多方案的批量发起(后端保证蕴含 contractV2);
 *  schemeEdit = 新方案编辑(新界面 + 新编辑命令 PATCH;关 = 兼容区整稿保存)。 */
export interface ProjectEntries {
  contractV2: boolean
  schemeBatch: boolean
  schemeEdit: boolean
}

export interface ProjectContext {
  id: number
  uid: string
  kind: string
  name: string
  isDefault: boolean
  status: string
  /** 请求者在本项目的角色(admin / member / user);非成员(私有空间所有者、
   *  公共库读者)为 null —— 私有空间不落成员行,治理由表 C 的 o 谓词表达 */
  myRole?: string | null
  effectivePermissions: ProjectBehaviors
  capabilities: Record<string, boolean>
  configuration: {
    defaultEnvironmentId: number | null
    defaultEnvironmentName: string | null
  }
  /** 新入口在本项目的开放状态(改造计划 S15)。旧后端没有这个字段(undefined)
   *  = 落到 utils/exec-contract 的兜底:v2 / 批量关、新方案编辑开。 */
  entries?: ProjectEntries
}

export function getProjectContext(id: number): Promise<ProjectContext> {
  return http.get<ProjectContext>(`/projects/${id}/context`).then((r) => r.data)
}

/** 建项目 / 私有空间。缺省 kind = 协作项目(需 ops.write,且带首个项目管理员);
 *  kind='private' = 自己的另一个私有空间(所有登录用户可建,不落成员行 —— 不能带
 *  firstAdminUserId,后端 422 private_space_no_admin_member)。 */
export function createProject(body: {
  name: string
  description?: string
  kind?: 'private' | 'normal'
  firstAdminUserId?: number
}): Promise<ProjectOut> {
  return http.post<ProjectOut>('/projects', body).then((r) => r.data)
}

/** 切换默认私有空间(§4:每用户恰一个默认;目标须为本人 active 的私有空间,
 *  门 = project.update)。后端 409 default_space_switch_conflict = 并发切换撞
 *  唯一索引,提示重试。 */
export function setDefaultSpace(id: number): Promise<ProjectOut> {
  return http.post<ProjectOut>(`/projects/${id}/set-default`).then((r) => r.data)
}

export function patchProject(id: number, body: {
  name?: string
  description?: string
}): Promise<ProjectOut> {
  return http.patch<ProjectOut>(`/projects/${id}`, body).then((r) => r.data)
}

// ── 归属解析(切片 12:D5 复制「到我的」/ 公共层 carry 寻址)────────
/** 调用者的默认私有空间 id(§4:每用户恰一个;「复制到我的」的显式
 *  targetProjectId)。listProjects 同源可见性。**不做进程内缓存**:默认位
 *  会在同一会话内换人(项目页 / 设置页「设为默认空间」、归档默认空间),
 *  缓存会把副本落到旧默认空间 —— 每次现取,服务端 isDefault 是唯一来源
 *  (只在复制这类一次性动作里调用,代价是一次列表请求)。 */
export async function getDefaultPrivateSpaceId(): Promise<number> {
  const rows = await listMemberProjects()
  const hit = rows.find((p) => p.kind === 'private' && p.isDefault === true)
  if (!hit) throw new Error('默认私有空间不存在(§4 契约违例)')
  return hit.id
}

let cachedPublicProject: number | null = null
/** 公共项目 id(公共层 carry/模板寻址 = 公共项目路径;listProjects
 *  对全员含公共项目,AC-51 同源)。进程内缓存。 */
export async function getPublicProjectId(): Promise<number> {
  if (cachedPublicProject != null) return cachedPublicProject
  const rows = await listProjects()
  const hit = rows.find((p) => p.kind === 'public')
  if (!hit) throw new Error('公共项目不在可见项目列表')
  cachedPublicProject = hit.id
  return hit.id
}

/** 模块页路径的寻址键(场景 / 场景集两个列表模块)。 */
export type ListModuleKey = 'scenarios' | 'suites'

/** 「我的」列表页直达地址 = 默认私有空间的 `<module>` 模块页(§4:每用户恰一
 *  个默认私有空间;没有默认位时取首个私有空间)。可见性与 listMemberProjects
 *  同源,同样不缓存;一个私有空间都没有、或请求失败,回落项目列表。 */
export async function privateSpaceModuleUrl(module: ListModuleKey): Promise<string> {
  const projects = await listMemberProjects().catch(() => [])
  const space = projects.find((p) => p.kind === 'private' && p.isDefault)
    ?? projects.find((p) => p.kind === 'private')
  return space ? `/projects/${space.id}/${module}` : '/projects'
}

/** 「公共」列表页直达地址 = 公共项目的 `<module>` 模块页(公共项目 id 是运行时
 *  数据,现取不缓存);没有公共项目、或请求失败,回落项目列表。 */
export async function publicProjectModuleUrl(module: ListModuleKey): Promise<string> {
  const pub = (await listProjects().catch(() => [])).find((p) => p.kind === 'public')
  return pub ? `/projects/${pub.id}/${module}` : '/projects'
}

/** S7.3 装载状态 = 成员凭证清单(只读不落库):项目场景引用的条目 ×
 * 成员已绑/未绑(门 = 项目成员;公共项目 422)。 */
export interface SlotStatusMember {
  userId: number
  username: string
  displayName: string
  bound: boolean
}

export interface SlotStatusRow {
  slot: string
  scenarios: string[]
  members: SlotStatusMember[]
  /** authz M2a S8:项目凭证已覆盖该槽(成员可切换为项目凭证执行) */
  projectBound?: boolean
}

export function getSlotStatus(id: number): Promise<{ slots: SlotStatusRow[] }> {
  return http.get<{ slots: SlotStatusRow[] }>(`/projects/${id}/slot-status`)
    .then((r) => r.data)
}

export function deleteProject(id: number): Promise<void> {
  return http.delete(`/projects/${id}`).then(() => undefined)
}

/** 归档(§13.1:归档冻结新写入与执行,历史按授权可读;UPC M4 切片 11
 *  settings 模块消费)。后端返回归档后的 ProjectOut。 */
export function archiveProject(id: number): Promise<ProjectOut> {
  return http.post<ProjectOut>(`/projects/${id}/archive`).then((r) => r.data)
}

/** 恢复为活跃(archived → active;同一生命周期面)。 */
export function restoreProject(id: number): Promise<ProjectOut> {
  return http.post<ProjectOut>(`/projects/${id}/restore`).then((r) => r.data)
}

/** 私有空间转移(§4;表 C `project.transfer`,仅私有空间属主):空间整体换
 *  属主,内容留在原地;原属主的订阅暂停、执行置取消位、未投递的回调作废、
 *  在途的加入申请撤回。204 = 已转移,不回项目体 —— 原属主此刻已看不见这个
 *  空间。端点自己的约束都带可读文案,界面原样给出:409 project_name_taken
 *  (受让人名下已有同名空间)/ default_space_protected(转的是默认空间且没有
 *  别的活跃空间)/ transfer_conflict(与另一笔操作撞上,重试即可)。 */
export function transferPrivateSpace(id: number, toUserId: number): Promise<void> {
  return http.post(`/projects/${id}/transfer`, { toUserId }).then(() => undefined)
}

// ── settings 聚合读写(切片 7 契约;§9 之外唯一增量契约)──────────
/** 默认环境的唯一写面(切片 7 裁定:旧 PATCH /projects/{id} 去掉
 *  defaultEnvironmentId,再带即 422 —— M4 切片 11 settings 模块接本面)。 */
export interface ProjectSettings {
  projectId: number
  defaultEnvironmentId: number | null
  defaultEnvironmentName: string | null
  /** 加入方式(切片 3):只有普通项目有,其余 null */
  joinMode?: ProjectJoinMode | null
}

export function getProjectSettings(id: number): Promise<ProjectSettings> {
  return http.get<ProjectSettings>(`/projects/${id}/settings`).then((r) => r.data)
}

/** 显式传 null = 清空,未传 = 不动(后端按 model_fields_set 区分)。
 *  joinMode 同理(传 null 也算不动);只有请求里带了它,私有空间 / 公共库
 *  才回 409 project_kind_no_members —— 只改默认环境的请求照旧。 */
export function patchProjectSettings(
  id: number,
  body: { defaultEnvironmentId?: number | null; joinMode?: ProjectJoinMode },
): Promise<ProjectSettings> {
  return http.patch<ProjectSettings>(`/projects/${id}/settings`, body)
    .then((r) => r.data)
}

export function listMembers(id: number): Promise<ProjectMember[]> {
  return http.get<ProjectMember[]>(`/projects/${id}/members`).then((r) => r.data)
}

// ── 加入项目(私有空间与协作项目补全 · 切片 3)─────────────────────
/** 加入申请的状态:pending 待审批 | approved 已批准 | rejected 已驳回(带
 *  理由,可以重新申请)| withdrawn 本人撤回 | superseded 待审批期间本人经
 *  别的路成了成员,申请随之关闭。 */
export type ProjectJoinRequestStatus =
  | 'pending' | 'approved' | 'rejected' | 'withdrawn' | 'superseded'

/** 加入方式申请的位名(与后端登记逐一对应,授权体系切片 2b ③;与加入项目申请
 *  同形,批准 / 驳回的门是 member.manage;适配在 utils/rowCaps.ts)。 */
export const JOIN_REQUEST_BITS = ['approve', 'reject', 'withdraw'] as const
export type JoinRequestCapabilities = Record<(typeof JOIN_REQUEST_BITS)[number], boolean>

export interface ProjectJoinRequest {
  id: number
  projectId: number
  projectName: string
  status: ProjectJoinRequestStatus
  /** 批准时定的成员角色(仅 approved) */
  role: ProjectRole | null
  /** 驳回理由(仅 rejected) */
  reason: string
  createdAt: string | null
  decidedAt: string | null
  /** 行能力位(授权体系切片 2b ③起下发):「我的申请」与裁决清单每行都带 */
  capabilities?: JoinRequestCapabilities
}

/** 裁决面多带申请人 */
export interface ProjectJoinRequestWithApplicant extends ProjectJoinRequest {
  userId: number
  username: string
  displayName: string
}

/** 加入入口(项目门之外)。按**后端锁内读到的**加入方式走:可直接加入 →
 *  直接成为只读成员(outcome=joined);需申请 → 落一条待审批申请(outcome=
 *  pending)。页面停在旧设置上点按钮也不会错,以返回的 outcome 为准。
 *  端点自己的约束都带可读文案:404(不是普通项目或不存在)/ 409
 *  project_not_active(已归档)/ member_exists(已是成员)/
 *  join_request_exists(已有待审批的申请)。 */
export function joinProject(
  projectId: number,
): Promise<{ projectId: number; outcome: 'joined' | 'pending' }> {
  return http.post(`/project-join-requests`, { projectId }).then((r) => r.data)
}

/** 我的申请:每个项目只回最新一条(id 最大),按 id 倒序 —— 重新申请后
 *  不再显示旧的驳回理由。 */
export function listMyJoinRequests(): Promise<ProjectJoinRequest[]> {
  return http.get<ProjectJoinRequest[]>('/project-join-requests').then((r) => r.data)
}

export function withdrawJoinRequest(requestId: number): Promise<ProjectJoinRequest> {
  return http.post(`/project-join-requests/${requestId}/withdraw`).then((r) => r.data)
}

/** 项目里待审批的加入申请,先来先审(门 = member.manage:项目管理员)。 */
export function listProjectJoinRequests(
  projectId: number,
): Promise<ProjectJoinRequestWithApplicant[]> {
  return http.get<ProjectJoinRequestWithApplicant[]>(
    `/projects/${projectId}/join-requests`).then((r) => r.data)
}

/** 批准:role 不传 = 只读成员;后到的一方 409 not_pending(并发裁决)。 */
export function approveJoinRequest(
  projectId: number, requestId: number, role?: ProjectRole,
): Promise<ProjectJoinRequest> {
  return http.post<ProjectJoinRequest>(
    `/projects/${projectId}/join-requests/${requestId}/approve`,
    role ? { role } : {}).then((r) => r.data)
}

/** 驳回:理由申请人看得到;被驳回的人可以重新申请。 */
export function rejectJoinRequest(
  projectId: number, requestId: number, reason?: string,
): Promise<ProjectJoinRequest> {
  return http.post<ProjectJoinRequest>(
    `/projects/${projectId}/join-requests/${requestId}/reject`,
    reason ? { reason } : {}).then((r) => r.data)
}

// ── 项目资源绑定(V1.2 概览右栏,只读;docs/project_view/…-V1.2 §3.1)──
/** 绑定区块:service 服务集成 / document 关联文档 / link 快捷链接。 */
export type ProjectBindingCategory = 'service' | 'document' | 'link'

export interface ProjectBinding {
  category: ProjectBindingCategory
  name: string
  detail: string | null
  url: string
  sortOrder: number
}

/** 平铺数据源,前端按 category 分组渲染;读门与成员列表同口径。 */
export function listProjectBindings(
  id: number,
): Promise<{ items: ProjectBinding[] }> {
  return http.get<{ items: ProjectBinding[] }>(`/projects/${id}/bindings`)
    .then((r) => r.data)
}

export function addMember(
  id: number, body: { userId: number; role?: ProjectRole },
): Promise<ProjectMember> {
  return http.post<ProjectMember>(`/projects/${id}/members`, body)
    .then((r) => r.data)
}

export function patchMember(
  id: number, userId: number, role: ProjectRole,
): Promise<ProjectMember> {
  return http.patch<ProjectMember>(
    `/projects/${id}/members/${userId}`, { role }).then((r) => r.data)
}

export function removeMember(id: number, userId: number): Promise<void> {
  return http.delete(`/projects/${id}/members/${userId}`).then(() => undefined)
}

/** 动线评审高#2:改角色 / 移除前的只读影响预览 —— 负责人令牌失格名单 +
 *  将暂停的订阅(按 ``action`` 算:remove/leave/disable 才有订阅联动;
 *  change_role 按 targetRole 判令牌失格,不带 = 保守口径只提示令牌)。
 *  403/404 由调用方按普通错误处理;预览失败不拦操作(紧急移除仍可
 *  直接执行,预览不是闸)。 */
export type RoleImpactAction = 'change_role' | 'remove' | 'leave' | 'disable'

export function getRoleImpact(
  id: number, userId: number,
  action?: RoleImpactAction, targetRole?: ProjectRole,
): Promise<RoleImpact> {
  return http.get<RoleImpact>(
    `/projects/${id}/members/${userId}/role-impact`,
    { params: { action, targetRole } },
  ).then((r) => r.data)
}

/** 自助退出项目(D9):任意成员可退;末位有效项目管理员 409
 *  last_project_admin,归档项目 409 project_not_active,非成员与不存在同形
 *  404。成功 204,不返回内容。 */
export function leaveProject(id: number): Promise<void> {
  return http.post(`/projects/${id}/members/leave`).then(() => undefined)
}

/** S1-e:转移维护者(公共项目对象;resource ∈ scenarios|suites|report-definitions) */
export function transferMaintenance(
  resource: 'scenarios' | 'suites' | 'report-definitions',
  id: string | number, toUserId: number,
): Promise<{ transferredTo: number }> {
  return http.post(`/${resource}/${id}/transfer`, { toUserId })
    .then((r) => r.data)
}

/** D9:转为平台模板(Admin+;模板须在公共项目) */
export function platformizeTask(
  taskId: number,
): Promise<{ platformTemplate: boolean }> {
  return http.post(`/integration/tasks/${taskId}/platformize`)
    .then((r) => r.data)
}

// ── 实例 × 凭证匹配聚合────────────────────
// 配置页分区原由前端拼 5 路端点,此后一次拉齐;形状与面板 MatchRow 对齐。
export interface MatchAddress {
  service: string
  baseUrl: string
}

export interface MatchCredential {
  id: number
  /** 成员视图脱敏(空串) */
  username: string
  isDefault: boolean
}

export interface MatchInstance {
  system: string
  tags: string[]
  loginUrl: string | null
  line: string | null
  addresses: MatchAddress[]
  projectCredentials: MatchCredential[]
  personalCount: number
}

/** 实例 × 凭证匹配聚合。面级 canManage 随授权体系切片 1g 退役:能不能登记
 *  读 context 的 credential.manage(与凭证写门是同一个键)。 */
export interface InstanceCredentialMatch {
  envId: number
  instances: MatchInstance[]
}

export function getInstanceCredentialMatches(
  projectId: number, envId: number,
): Promise<InstanceCredentialMatch> {
  return http.get<InstanceCredentialMatch>(
    `/projects/${projectId}/instance-credential-matches`,
    { params: { envId } }).then((r) => r.data)
}
