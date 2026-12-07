/**
 * project-promotions — M2a S7.2 提升流程 API(加入项目 / 加入申请)。
 * 无冲突 → 立即复制(copied);有冲突 → pending 申请,项目管理员裁决。
 */
import http from './http'

/** 计划切片 5:值为 JSON 分型(对象/数组/数字/布尔/null 原样)——
 * wire 侧用 unknown 承载(展示层 conflictText 解码;递归 JSON 类型在
 * vue-tsc 模板检查下展开过深)。 */
export type PromotionJson = unknown

export interface PromotionConflict {
  service: string
  path: string
  /** 原件在源层的有效值(公共层 < 源容器层 < 源默认执行配置) */
  sourceValue: PromotionJson | null
  /** 项目层有效值(null = 项目层缺口/墓碑 —— 采纳原件值即补写) */
  projectValue: PromotionJson | null
  /** 计划切片 5:true = 该侧是墓碑(删除此坐标;采纳墓碑 → 目标层同写墓碑) */
  sourceRemoved?: boolean
  projectRemoved?: boolean
  scenarioId?: string   // 场景集提升:来自哪个成员场景
}

export interface PromotionMemberPlan {
  scenarioId: string
  action: 'reference' | 'promote'
  copyOf?: string       // reference:指向项目里既有的提升副本
  role: string
}

/** 身份条目分区行(决策 1 阶段 4 §5):slots 的逐条目明细 —— 授权与
 *  项目池账户就绪是呈现提示,不拦执行(执行解析不查授权表)。 */
export interface PromotionIdentityEntry {
  aliasName: string
  baseService: string
  envLabel: string
  registered: boolean
  granted: boolean
  projectAccountReady: boolean
}

export interface PromotionAnalysis {
  services: string[]
  conflicts: PromotionConflict[]
  blockers: { scenarioId: string; reason: string }[]
  slots: string[]
  memberPlan?: PromotionMemberPlan[]
  identityEntries?: PromotionIdentityEntry[]
}

/** 加入项目申请的位名(与后端登记逐一对应,授权体系切片 2b ③;适配在
 *  utils/rowCaps.ts):批准、驳回读各自的上界;撤回 = 申请人本人 ∧ 待审批,
 *  端点不过项目门(被移出项目、项目归档后仍可撤回)。 */
export const PROMOTION_BITS = ['approve', 'reject', 'withdraw'] as const
export type PromotionCapabilities = Record<(typeof PROMOTION_BITS)[number], boolean>

export interface PromotionOut {
  id: number
  projectId: number
  kind: 'scenario' | 'suite'
  sourceId: string
  applicantId: number
  status: 'pending' | 'approved' | 'rejected' | 'withdrawn'
  conflicts: PromotionConflict[]
  resolution: {
    decisions?: { service: string; path: string; use: string }[]
    reason?: string
    decidedBy?: number
    decidedAt?: string
    immediate?: boolean
  } | null
  note: string
  createdAt: string | null
  updatedAt: string | null
  sourceChangedSinceApplication?: boolean
  copy?: { scenarioId?: string; suiteId?: number; copiedScenarioIds?: string[] }
  /** 行能力位(授权体系切片 2b ③起下发;裁决与撤回的回包不带 —— 那时申请
   *  已离开待审批) */
  capabilities?: PromotionCapabilities
}

export function analyzePromotion(
  projectId: number, body: { kind: 'scenario' | 'suite'; sourceId: string },
): Promise<PromotionAnalysis> {
  return http.post(`/projects/${projectId}/promotions/analyze`, body)
    .then((r) => r.data)
}

export function createPromotion(
  projectId: number, body: { kind: 'scenario' | 'suite'; sourceId: string },
): Promise<{ status: 'copied' | 'pending'; promotionId?: number;
  conflicts?: PromotionConflict[];
  copy?: { scenarioId?: string; suiteId?: number } }> {
  return http.post(`/projects/${projectId}/promotions`, body)
    .then((r) => r.data)
}

export function listPromotions(
  projectId: number, status?: string,
): Promise<{ items: PromotionOut[] }> {
  return http.get(`/projects/${projectId}/promotions`, {
    params: status ? { status } : undefined,
  }).then((r) => r.data)
}

export function getPromotion(id: number): Promise<PromotionOut> {
  return http.get(`/project-promotions/${id}`).then((r) => r.data)
}

export function approvePromotion(
  id: number, decisions: { service: string; path: string;
    use: 'source' | 'project'; sourceValue?: PromotionJson | null;
    removed?: boolean }[],
): Promise<PromotionOut> {
  return http.post(`/project-promotions/${id}/approve`, { decisions })
    .then((r) => r.data)
}

export function rejectPromotion(id: number, reason: string): Promise<PromotionOut> {
  return http.post(`/project-promotions/${id}/reject`, { reason })
    .then((r) => r.data)
}

export function withdrawPromotion(id: number): Promise<PromotionOut> {
  return http.post(`/project-promotions/${id}/withdraw`)
    .then((r) => r.data)
}
