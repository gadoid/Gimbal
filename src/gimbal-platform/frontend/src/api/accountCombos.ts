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
 *  形状不在前端收窄)。原有组合(service_alias)的形状。 */
export interface AccountComboEntry {
  service: string
  alias: string
}

/** 两代组合同表(第四步第一片,2026-12-27):service_alias = 原有组合
 *  (服务 → 身份条目,运行方案可绑);participant = 参与者组合(一个系统、
 *  每个基础服务一条 {参与者键: 身份条目名},只给项目执行配置的服务条目
 *  引用,不绑方案、不参与默认预选)。存量行不带 kind 时按 service_alias。 */
export type AccountComboKind = 'service_alias' | 'participant'

/** 参与者组合的条目形状(kind = 'participant' 时)。 */
export interface AccountComboParticipantEntry {
  service: string
  participants: Record<string, string>
}

/** 引用这份组合的项目执行配置(参与者组合的详情与删除冲突清单;
 *  configReferenceCount = 这样的配置套数)。 */
export interface AccountComboConfigRef {
  configId: number
  configName: string
  /** 引用它的服务条目(一套配置里可以有几个服务条目引用同一份组合) */
  services: string[]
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

/** 账户组合的行(列表与详情共用的字段;条目的形状随 ``kind`` 走 —— 取哪
 *  一代就按 ``listAccountCombos`` 的重载收窄成下面两个类型)。 */
interface AccountComboRowBase {
  id: number
  projectId: number
  name: string
  description: string
  isDefault: boolean
  revision: number
  referenceCount: number
  schemes?: AccountComboSchemeRef[]
  /** 行能力位(授权体系切片 2b ④起下发):前端据此显隐行内动作 */
  capabilities?: AccountComboCapabilities
  /** 代次(第四步第一片):存量行 / 不带 = 原有组合 */
  kind?: AccountComboKind
  /** 参与者组合所属的系统(第四步第二片):保存时校验「全部条目同一系统」
   *  算出来的那一个;原有组合不带这个键 */
  system?: string
  /** 被几套项目执行配置引用(两代都有;原有组合目前恒为 0) */
  configReferenceCount?: number
  /** 引用它的项目执行配置(详情与写回包带;列表恒为空表。被引用时删除
   *  409 account_combo_in_use) */
  configs?: AccountComboConfigRef[]
}

/** 原有组合的行(按 kind = 'service_alias' 取回):条目一定是 {service, alias}。 */
export interface ServiceAliasComboRow extends AccountComboRowBase {
  kind: 'service_alias'
  entries: AccountComboEntry[]
}

/** 参与者组合的行(按 kind = 'participant' 取回):条目是 {service, participants}。 */
export interface ParticipantComboRow extends AccountComboRowBase {
  kind: 'participant'
  entries: AccountComboParticipantEntry[]
}

/** 不按 kind 取(两代混在一起)/ 按 id 取详情:条目形状随行的 kind 走,
 *  用之前先看 kind(后端恒下发;旧后端不带,按 service_alias 看)。 */
export interface AccountComboRow extends AccountComboRowBase {
  kind?: AccountComboKind
  entries: Array<AccountComboEntry | AccountComboParticipantEntry>
}

export interface AccountComboCreateInput {
  name: string
  description?: string
  entries?: Array<AccountComboEntry | AccountComboParticipantEntry>
  /** 默认组合只作新方案预选提示(§5.1),不参与解析;参与者组合不带 */
  isDefault?: boolean
  /** 缺省 = 原有组合;参与者组合(第四步第一片)的创建界面自第二片开放
   *  (ParticipantCombosPanel),第三片起执行配置编辑器的「提取为组合」共用 */
  kind?: AccountComboKind
}

/** 整体替换式 PATCH:None/缺省 = 不改;entries 显式给值(含 [])则整体
 *  替换,条目有实质变化 revision +1。 */
export interface AccountComboUpdateInput {
  name?: string
  description?: string
  entries?: Array<AccountComboEntry | AccountComboParticipantEntry>
}

/** 单条目诊断(§8.3 ref 语义,聚合布尔零明文):ok = 结构可保存
 *  (aliasRegistered ∧ baseMatch);装载/项目池为 Advisory 运行信号。
 *  参与者组合的一条「服务 × 参与者键 → 条目」摊成一行:alias = 身份条目,
 *  participantKey = 这一行是哪个参与者键(原有组合不带)。 */
export interface ComboEntryDiagnosis {
  service: string | null
  alias: string | null
  participantKey?: string | null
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

/** 列表;``kind`` = 只看一代(第四步第一片,后端 ?kind= 过滤)—— 取哪一代,
 *  条目类型就收窄成那一代的形状;不带 = 全部(两代混在一起,用之前看 kind)。 */
export function listAccountCombos(
  projectId: number, kind: 'service_alias',
): Promise<ServiceAliasComboRow[]>
export function listAccountCombos(
  projectId: number, kind: 'participant',
): Promise<ParticipantComboRow[]>
export function listAccountCombos(projectId: number): Promise<AccountComboRow[]>
export function listAccountCombos(
  projectId: number, kind?: AccountComboKind,
): Promise<AccountComboRow[]> {
  return http
    .get<AccountComboRow[]>(`/projects/${projectId}/account-combos`, {
      params: kind ? { kind } : undefined,
    })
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
 *  跳过候选探测,只做条目诊断。草稿条目两代形状都收(第四步第一片:参与者
 *  组合的探测带参与者条目与 ``kind``;未知的 kind 422)。 */
export function probeComboContext(
  projectId: number,
  draft: {
    name?: string
    entries?: Array<AccountComboEntry | AccountComboParticipantEntry>
    kind?: AccountComboKind
  },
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
