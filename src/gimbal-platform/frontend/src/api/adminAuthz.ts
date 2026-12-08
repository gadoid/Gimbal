/**
 * adminAuthz.ts — 授权看板只读面(授权体系第 3 期;行为稿 §8.3)。
 *
 * 三个端点与用户管理同一能力门(users.manage)。回包里只有治理元数据:私有
 * 空间只给计数、令牌只给名称 / 状态 / 提示码、项目画像仅普通项目且不含任何
 * 内容数据(行为稿 §8.4「不越过数据面」)。查看他人的授权画像会写一条审计。
 *
 * 角色能力参照是既有单源的求值结果(表 A、表 C、能力矩阵、行级功能开关):
 * 看板不是策略来源 —— 前端只把求值结果排成表格,不在这里另判任何权限。
 */
import http from './http'
import type { AuditLogRow } from './admin'
import type { TokenStatus } from './access-tokens'
import type { ProjectJoinMode, ProjectRole } from './projects'
import type { PlatformRole } from '@/utils/platformRole'

/** 三类容器 */
export type AuthzKind = 'private' | 'public' | 'normal'

// ── ① 角色能力参照 ────────────────────────────────────────────────

export interface RefRole {
  role: PlatformRole
  capabilities: string[]
}

/** 表 A 的一项:哪几个平台角色持有它 */
export interface RefCapability {
  name: string
  roles: PlatformRole[]
}

export interface RefPlatform {
  roles: RefRole[]
  capabilities: RefCapability[]
}

/** 表 C 的一格:备选项之间是「或」;每个备选项是一串合取项(谓词缩写、
 *  row、或表 A 的能力名)。空 = 这个容器不开放此行为 */
export interface RefCell {
  alternatives: string[][]
}

export interface RefBehavior {
  key: string
  /** 生命周期档(后端 Life 的值) */
  life: string
  /** 这些项目状态下这一行为被冻结 */
  frozenIn: string[]
  /** 「无项目」列的登记原文 */
  noProject: string
  cells: Record<AuthzKind, RefCell>
}

/** 主体矩阵的一列:代进去求值的主体形态 */
export interface RefColumn {
  id: string
  /** 成员角色(普通项目的三列);私有空间属主列与公共库两列为 null */
  role: ProjectRole | null
  /** 是不是「私有空间属主」这一列 */
  owner: boolean
  /** 求值时代进去的平台角色 */
  platformRole: PlatformRole
}

/** 能做 / 看行(行上的资格另判)/ 另需平台能力 / 不能 */
export type RefVerdict = 'yes' | 'row' | 'platform' | 'no'

export interface RefMatrix {
  columns: RefColumn[]
  cells: Record<string, Record<string, RefVerdict>>
}

export interface RefBehaviors {
  keys: string[]
  table: RefBehavior[]
  matrices: Record<AuthzKind, RefMatrix>
}

/** 能力开关:三类容器各是开 / 关 / 不适用(不适用 = 这类容器没有这个面) */
export interface RefCapabilitySwitch {
  name: string
  kinds: Record<AuthzKind, boolean | null>
}

/** 行级功能开关:某一类对象上的某一项功能,在三类容器里开不开 */
export interface RefRowFeature {
  objectType: string
  feature: string
  kinds: Record<AuthzKind, boolean>
}

/** 整类随模块开关的对象类型:它的每个位跟着哪一个能力开关 */
export interface RefRowType {
  objectType: string
  capability: string
}

export interface RefSwitches {
  kinds: AuthzKind[]
  capabilities: RefCapabilitySwitch[]
  rowFeatures: RefRowFeature[]
  rowTypes: RefRowType[]
}

/** 行能力参照矩阵的一列:容器 × 主体形态(JWT 用户) */
export interface RefRowColumn {
  id: string
  kind: AuthzKind
  role: ProjectRole | null
  owner: boolean
  maintainer: boolean
  platformRole: PlatformRole
}

/** 能做 / 看条件(随行状态或本人与该行的关系)/ 不能 */
export type RefRowVerdict = 'yes' | 'cond' | 'no'

export interface RefRowBit {
  feature: string
  bound: string | null
  life: string | null
  frozenIn: string[]
  jwtOnly: boolean
  cells: Record<string, RefRowVerdict>
  conditions: string[]
}

export interface RefRowObject {
  objectType: string
  tokenNarrowing: string | null
  bits: RefRowBit[]
}

export interface RefRowCapabilities {
  columns: RefRowColumn[]
  objects: RefRowObject[]
  factLabels: Record<string, string>
}

export interface AuthzReference {
  platform: RefPlatform
  behaviors: RefBehaviors
  switches: RefSwitches
  /** 合取项缩写的人话(o 属主 / mem 任意成员 / con 可写角色 / pad 项目管理员 …) */
  vocabulary: Record<string, string>
  rowCapabilities: RefRowCapabilities
}

// ── ② 用户授权画像 ────────────────────────────────────────────────

/** 令牌概要:名称、状态、提示码 —— 提示码以外没有任何标识符或秘密 */
export interface TokenBrief {
  id: number
  name: string
  kind: string
  status: TokenStatus
  hint: string
  expiresAt: string | null
  lastUsedAt: string | null
  createdAt: string | null
}

export interface ProjectTokenBrief extends TokenBrief {
  projectId: number
  projectName: string
}

/** 所在的一个普通项目与在其中的角色。soleAdmin = 他是这个项目唯一有效的
 *  项目管理员(停用或删除他之前要知道的事) */
export interface Membership {
  projectId: number
  projectName: string
  status: string
  role: ProjectRole
  soleAdmin: boolean
  addedAt: string | null
}

export interface AuthzUserProfile {
  id: number
  username: string
  displayName: string | null
  role: PlatformRole
  isActive: boolean
  createdAt: string
  capabilities: string[]
  memberships: Membership[]
  /** 只给计数:私有空间的名称与内容不出现 */
  privateSpaceCount: number
  personalTokens: TokenBrief[]
  /** 他现负责的项目令牌 */
  projectTokens: ProjectTokenBrief[]
  /** 等他确认接任的 */
  pendingTokens: ProjectTokenBrief[]
  /** 落到他身上的授权变更:最新在前,只带最近一页;全量在变更流水按人筛 */
  trailTotal: number
  trail: AuditLogRow[]
}

// ── ③ 项目授权画像 ────────────────────────────────────────────────

export interface RowFeatureState {
  objectType: string
  feature: string
  enabled: boolean
}

export interface MemberRow {
  userId: number
  username: string
  displayName: string | null
  isActive: boolean
  role: ProjectRole
  soleAdmin: boolean
  addedAt: string | null
}

export interface PendingJoin {
  id: number
  userId: number
  username: string
  displayName: string | null
  createdAt: string
}

export interface PendingPromotion {
  id: number
  applicantId: number
  applicantName: string
  kind: string
  sourceId: string
  createdAt: string
}

export interface ProjectTokenRow {
  id: number
  name: string
  status: TokenStatus
  hint: string
  expiresAt: string | null
  holderId: number
  holderName: string
  pendingHolderId: number | null
  pendingHolderName: string | null
}

export interface AuthzProjectProfile {
  id: number
  name: string
  status: string
  joinMode: ProjectJoinMode | null
  createdAt: string
  /** 这类容器的能力开关 */
  capabilities: Record<string, boolean>
  /** 逐位的行级功能开关 */
  rowFeatures: RowFeatureState[]
  members: MemberRow[]
  joinRequests: PendingJoin[]
  promotions: PendingPromotion[]
  tokens: ProjectTokenRow[]
}

/** 角色能力参照:纯求值,不查库 */
export function getAuthzReference(): Promise<AuthzReference> {
  return http.get<AuthzReference>('/admin/authz/reference').then((r) => r.data)
}

/** 用户授权画像。看别人的会写一条审计(authz.profile.read),超管对超管也写 */
export function getAuthzUserProfile(userId: number): Promise<AuthzUserProfile> {
  return http.get<AuthzUserProfile>(`/admin/authz/users/${userId}`).then((r) => r.data)
}

/** 项目授权画像:仅普通项目;私有空间、公共库与不存在的 id 一律 404 */
export function getAuthzProjectProfile(projectId: number): Promise<AuthzProjectProfile> {
  return http.get<AuthzProjectProfile>(`/admin/authz/projects/${projectId}`).then((r) => r.data)
}
