/**
 * api/accountCombos.ts — 账户组合 API client(组合 v4 §5 / §9;UPC M4
 * 切片 13 前端从零交付)。
 *
 * 组合 = 服务 → 已登记身份条目的引用集,归属真实项目(路径 = 唯一
 * 归属;§10 设计:不设归属单选)。方案经 ``accountComboId`` 绑定
 * (§16.1,绑定写面在 /scenarios/{sid}/run-schemes,本文件只管理组合
 * 资源与只读诊断/探测面):
 *
 * - GET    /projects/{pid}/account-combos           列表(含引用计数)
 * - POST   /projects/{pid}/account-combos           新建(项目内名称唯一)
 * - GET    /{combo_id}                              详情 + 引用方案清单
 * - PATCH  /{combo_id}                              整体替换式改(条目变化 rev+1)
 * - POST   /{combo_id}/set-default                  换默认(旧默认自动摘除)
 * - DELETE /{combo_id}                              删除(被引用 409 in_use + 清单)
 * - POST   /{combo_id}/probe-context                探测上下文(草稿探测,无副作用;
 *                                                   切片 7 增项,不得 mock)
 * - GET    /{combo_id}/diagnosis                    既有组合诊断(零明文,聚合布尔)
 *
 * 错误码(契约快照):409 account_combo_name_exists /
 * account_combo_in_use;422 account_combo_entry_invalid /
 * account_combo_capability_disabled(Public 关闭,registry 判定)/
 * account_combo_not_found / account_combo_scope_mismatch(绑定面)。
 */
import http from '@/api/http'

/** 组合条目:服务键 → 身份条目名(一条一服务;后端 422 归一为域码,
 *  形状不在前端收窄)。 */
export interface AccountComboEntry {
  service: string
  alias: string
}

/** 引用方案行(详情/删除冲突清单;schemeId 是方案身份键)。 */
export interface AccountComboSchemeRef {
  comboId: number
  schemeId: string
  schemeName: string
  scenarioId: string
  scenarioName: string
}

/** 账户组合的位名(与后端登记逐一对应,授权体系切片 2b ④;适配在
 *  utils/rowCaps.ts)。 */
export const ACCOUNT_COMBO_BITS = ['edit', 'delete', 'setDefault'] as const
export type AccountComboCapabilities = Record<
  (typeof ACCOUNT_COMBO_BITS)[number], boolean>

/** 列表/详情视图(列表不带 schemes;详情带引用清单)。 */
export interface AccountComboRow {
  id: number
  projectId: number
  name: string
  description: string
  isDefault: boolean
  revision: number
  entries: AccountComboEntry[]
  referenceCount: number
  schemes?: AccountComboSchemeRef[]
  /** 行能力位(授权体系切片 2b ④起下发):前端据此显隐行内动作 */
  capabilities?: AccountComboCapabilities
}

export interface AccountComboCreateInput {
  name: string
  description?: string
  entries?: AccountComboEntry[]
  /** 默认组合只作新方案预选提示(§5.1),不参与解析 */
  isDefault?: boolean
}

/** 整体替换式 PATCH:None/缺省 = 不改;entries 显式给值(含 [])则整体
 *  替换,条目有实质变化 revision +1。 */
export interface AccountComboUpdateInput {
  name?: string
  description?: string
  entries?: AccountComboEntry[]
}

/** 单条目诊断(§8.3 ref 语义,聚合布尔零明文):ok = 结构可保存
 *  (aliasRegistered ∧ baseMatch);装载/项目池为 Advisory 运行信号。 */
export interface ComboEntryDiagnosis {
  service: string | null
  alias: string | null
  aliasRegistered: boolean
  baseMatch: boolean
  system: string | null
  instanceCount: number
  myAccountsLoaded: boolean
  projectAccountsAvailable: boolean
  ok: boolean
}

/** 探测上下文(切片 13 重试语义的判定源):nameExists ∧ exactMatch ∧
 *  matchingComboId —— 同名候选按 service 排序比较 {service, alias} 对,
 *  完全一致才可复用;entries = 草稿逐条诊断。 */
export interface ComboProbeContext {
  projectId: number
  nameExists: boolean
  exactMatch: boolean
  matchingComboId: number | null
  entries: ComboEntryDiagnosis[]
}

function enc(v: number | string): string {
  return encodeURIComponent(String(v))
}

export function listAccountCombos(projectId: number): Promise<AccountComboRow[]> {
  return http
    .get<AccountComboRow[]>(`/projects/${projectId}/account-combos`)
    .then(({ data }) => data)
}

export function createAccountCombo(
  projectId: number, body: AccountComboCreateInput,
): Promise<AccountComboRow> {
  return http
    .post<AccountComboRow>(`/projects/${projectId}/account-combos`, body)
    .then(({ data }) => data)
}

export function getAccountCombo(
  projectId: number, comboId: number,
): Promise<AccountComboRow> {
  return http
    .get<AccountComboRow>(
      `/projects/${projectId}/account-combos/${enc(comboId)}`)
    .then(({ data }) => data)
}

export function updateAccountCombo(
  projectId: number, comboId: number, body: AccountComboUpdateInput,
): Promise<AccountComboRow> {
  return http
    .patch<AccountComboRow>(
      `/projects/${projectId}/account-combos/${enc(comboId)}`, body)
    .then(({ data }) => data)
}

export function setDefaultAccountCombo(
  projectId: number, comboId: number,
): Promise<AccountComboRow> {
  return http
    .post<AccountComboRow>(
      `/projects/${projectId}/account-combos/${enc(comboId)}/set-default`)
    .then(({ data }) => data)
}

export function deleteAccountCombo(
  projectId: number, comboId: number,
): Promise<void> {
  return http
    .delete(`/projects/${projectId}/account-combos/${enc(comboId)}`)
    .then(() => undefined)
}

/** 探测上下文(草稿探测,POST 携带草稿,无任何副作用):``name`` 缺省
 *  跳过候选探测,只做条目诊断。 */
export function probeComboContext(
  projectId: number, draft: { name?: string; entries: AccountComboEntry[] },
): Promise<ComboProbeContext> {
  return http
    .post<ComboProbeContext>(
      `/projects/${projectId}/account-combos/probe-context`, draft)
    .then(({ data }) => data)
}

/** 既有组合诊断(查看者 = 本人池;项目池仅 normal 项目)。 */
export function getComboDiagnosis(
  projectId: number, comboId: number,
): Promise<ComboProbeContext> {
  return http
    .get<ComboProbeContext>(
      `/projects/${projectId}/account-combos/${enc(comboId)}/diagnosis`)
    .then(({ data }) => data)
}
