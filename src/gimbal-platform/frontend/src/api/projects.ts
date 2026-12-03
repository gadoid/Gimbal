/** M2a S1.4/S1.8:项目区管理面 API + 转移维护者/platformize。 */
import http from './http'

/** 项目角色:admin 项目管理员 / member 成员 / user 项目用户(M2b Q1,只读 + 执行) */
export type ProjectRole = 'admin' | 'member' | 'user'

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
  /** S7.0:请求者能否管理(项目管理员 ∨ Admin+;公共项目 = Admin+) */
  canManage?: boolean
  /** M2b Q1:请求者能否在项目内新建 / 修改(项目管理员 ∨ 成员;项目用户只读 + 执行) */
  canWrite?: boolean
  defaultEnvironmentId?: number | null
  /** 读面(S7.0):默认环境名 + 内容计数 —— 列表端点批量补齐;
   * pendingPromotions(待审批加入申请数)仅详情端点填 */
  defaultEnvironmentName?: string | null
  scenarioCount?: number
  suiteCount?: number
  taskCount?: number
  pendingPromotions?: number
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
}

export function listProjects(): Promise<ProjectOut[]> {
  return http.get<ProjectOut[]>('/projects').then((r) => r.data)
}

/** 项目详情(S7.0):公共项目全员可读;普通项目非成员 404 */
export function getProject(id: number): Promise<ProjectOut> {
  return http.get<ProjectOut>(`/projects/${id}`).then((r) => r.data)
}

/** §9 ProjectContext(UPC M4 切片 10):ProjectLayout 的统一上下文入口。
 *  effectivePermissions = 主体关系求值;capabilities = 容器能力矩阵;
 *  不返回秘密或全部对象级权限。可见性与列表同源:不可见统一 404 not_found
 *  (项目级失效的判定源之一,见 stores/project.ts)。 */
export interface ProjectContext {
  id: number
  uid: string
  kind: string
  name: string
  isDefault: boolean
  status: string
  effectivePermissions: Record<string, boolean>
  capabilities: Record<string, boolean>
  configuration: {
    defaultEnvironmentId: number | null
    defaultEnvironmentName: string | null
  }
}

export function getProjectContext(id: number): Promise<ProjectContext> {
  return http.get<ProjectContext>(`/projects/${id}/context`).then((r) => r.data)
}

export function createProject(body: {
  name: string
  description?: string
  firstAdminUserId: number
}): Promise<ProjectOut> {
  return http.post<ProjectOut>('/projects', body).then((r) => r.data)
}

export function patchProject(id: number, body: {
  name?: string
  description?: string
}): Promise<ProjectOut> {
  return http.patch<ProjectOut>(`/projects/${id}`, body).then((r) => r.data)
}

// ── 归属解析(切片 12:D5 复制「到我的」/ 公共层 carry 寻址)────────
let cachedDefaultSpace: { userId: number; id: number } | null = null
/** 调用者的默认私有空间 id(§4:每用户恰一个;「复制到我的」的显式
 *  targetProjectId)。listProjects 同源可见性;按当前用户缓存。 */
export async function getDefaultPrivateSpaceId(userId: number): Promise<number> {
  if (cachedDefaultSpace?.userId === userId) return cachedDefaultSpace.id
  const rows = await listProjects()
  const hit = rows.find((p) => p.kind === 'private' && p.isDefault === true)
  if (!hit) throw new Error('默认私有空间不存在(§4 契约违例)')
  cachedDefaultSpace = { userId, id: hit.id }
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

// ── settings 聚合读写(切片 7 契约;§9 之外唯一增量契约)──────────
/** 默认环境的唯一写面(切片 7 裁定:旧 PATCH /projects/{id} 去掉
 *  defaultEnvironmentId,再带即 422 —— M4 切片 11 settings 模块接本面)。 */
export interface ProjectSettings {
  projectId: number
  defaultEnvironmentId: number | null
  defaultEnvironmentName: string | null
}

export function getProjectSettings(id: number): Promise<ProjectSettings> {
  return http.get<ProjectSettings>(`/projects/${id}/settings`).then((r) => r.data)
}

/** 显式传 null = 清空,未传 = 不动(后端按 model_fields_set 区分)。 */
export function patchProjectSettings(
  id: number,
  body: { defaultEnvironmentId?: number | null },
): Promise<ProjectSettings> {
  return http.patch<ProjectSettings>(`/projects/${id}/settings`, body)
    .then((r) => r.data)
}

export function listMembers(id: number): Promise<ProjectMember[]> {
  return http.get<ProjectMember[]>(`/projects/${id}/members`).then((r) => r.data)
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

export interface InstanceCredentialMatch {
  envId: number
  canManage: boolean
  instances: MatchInstance[]
}

export function getInstanceCredentialMatches(
  projectId: number, envId: number,
): Promise<InstanceCredentialMatch> {
  return http.get<InstanceCredentialMatch>(
    `/projects/${projectId}/instance-credential-matches`,
    { params: { envId } }).then((r) => r.data)
}
