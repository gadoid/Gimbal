/**
 * suites.ts — Suite API client(成员层 P1 + 引用分享 P2 + Suite 层重构
 * 第 2 步:composition 整体保存 / 模式分流运行 / 运行记录 / 重跑失败
 * 单元 / 公共复制 / 最近运行摘要)。
 */
import http, { ApiError } from '@/api/http'
import type { ParticipantOverride } from '@/api/runs'

export type SuiteMode = 'aggregate' | 'chain' | 'fanout' | 'compose'
export type MemberRole = 'main' | 'before' | 'after'

/** 单元设置(mode_config.units.<scenarioId>;编排模式消费)。 */
export interface SuiteUnitConfig {
  ref?: string
  needs?: string[]
  repeat?: number
  nRuns?: number
  schemeId?: string | null
  row?: { datasetId: string; rowIndex: number } | null
  injectionEntryIds?: string[]
  map?: Record<string, string>
}

/** 编排配置(suites.mode_config;draft 标记服务端管理,保存时原样带回)。 */
export interface SuiteModeConfig {
  units?: Record<string, SuiteUnitConfig>
  parallel?: number
  nRuns?: number
  gates?: { metric: string; op: string; value: number }[]
  checks?: { on?: { bracket?: string; refs?: string[] }; strategy?: Record<string, unknown> }[]
  draft?: boolean
  [k: string]: unknown
}

export interface SuiteLatestRun {
  /** Suite 视图的编排通道字面量(后端硬编码 "suite_graph";N3 拆判定:
   * 这是 Suite 专属展示语义,不与「是否挂真实场景」的形态集合混用)。 */
  kind: 'suite' | 'batch'
  status?: string
  executionId?: number
  batchId?: string | null
  createdAt?: string | null
  finishedAt?: string | null
  passed?: number
  failed?: number
}

export interface SuiteSummary {
  suiteId: number
  name: string
  description: string
  visibility: string
  /** S7.1:所属项目 id(项目徽标;null/缺省 = 私有) */
  projectId?: number | null
  mode: string
  memberCount: number
  rev: number
  isDraft: boolean
  createdAt: string | null
  updatedAt: string | null
  latestRun?: SuiteLatestRun | null
  /** 发布者名(display_name 优先;仅列表端点填充)—— 公共场景集页 */
  ownerName?: string | null
  /** 行级能力位(DP-08 一期,后端 services/row_caps 单源求值):项目镜头
   *  列表 / 详情 / 保存回包恒带;全局聚合列表为 null。 */
  capabilities?: SuiteCapabilities | null
  hasPublicCopy?: boolean | null
}

/** 套件行级能力位:类型开关 ∧ 表 B 授权谓词 ∧ 行状态。transfer 本轮只下发。 */
export interface SuiteCapabilities {
  edit: boolean
  run: boolean
  copy: boolean
  share: boolean
  promote: boolean
  publish: boolean
  unpublish: boolean
  transfer: boolean
  delete: boolean
}

export interface SuitePage {
  items: SuiteSummary[]
  total: number
  page: number
  pageSize: number
}

export interface SuiteMemberItem {
  scenarioId: string
  name: string
  module: string
  visibility: string
  role: MemberRole
  sort: number
  addedAt: string | null
}

/** 套件详情。旧的 access / canEdit / canRun / canShare 投影随授权体系切片
 *  1g 退役:入口显隐一律读行级能力位 capabilities(单源;属主与非属主
 *  成员的差别体现在 edit / run / share 三位上)。 */
export interface SuiteDetail extends SuiteSummary {
  modeConfig: SuiteModeConfig | null
  members: SuiteMemberItem[]
}

/** 聚合模式运行结果(批次通道)。 */
export interface SuiteRunResult {
  batchId: string
  started: number[]
  skipped: { scenarioId: string; reason: string }[]
  dispatchWarnings: {
    scenarioId: string; executionId: number; message: string
  }[]
  totalRuns: number
}

/** 编排模式运行结果(一次编排执行)。 */
export interface SuiteOrchRunResult {
  executionId: number
  batchId: string
  mode: string
  units: number
  estimatedRuns: number
}

export interface CompositionMember {
  scenarioId: string
  role: MemberRole
}

export interface CompositionBody {
  rev: number
  mode: SuiteMode
  members: CompositionMember[]
  modeConfig: SuiteModeConfig
}

/** 409 suite_rev_conflict 附最新内容(自动保存冲突合并用)。 */
export interface RevConflict {
  currentRev: number
  latest: SuiteDetail
}

export interface SuiteRunItem {
  executionId?: number
  /** Suite 混排视图通道字面量(同 SuiteLatestRun.kind,Suite 专属)。 */
  kind: 'suite' | 'batch' | 'single'
  batchId?: string | null
  mode?: string | null
  status: string
  executions?: number[]
  totalRuns: number
  passed: number
  failed: number
  skipped?: number
  createdAt: string | null
  finishedAt?: string | null
  /** 判定门结论(第 3 步):执行器 gates.evaluated 事件的结构化落账;
   *  {gates: [{metric, op, value, actual, passed}], passed: boolean}。 */
  gatesEvaluated?: {
    gates: { metric: string; op: string; value: number; actual?: number; passed?: boolean }[]
    passed: boolean
  } | null
}

/** 校验回包里逐单元的生效明细(第五步 5-3;编排模式才有,聚合模式恒为空):
 *  页面稿 P12「按前置、成员、后置逐单元列出环境、身份和缺项」的数据源。
 *  纯展示、没有任何明文凭证(账户只给 id / 账号 / 环境 / 是否默认)。 */
export interface SuiteUnitParticipant {
  key: string
  display: string
  service: string
  label: string
  /** 解析到的身份条目;缺口为 null */
  identity: string | null
  /** 哪几步用到这一格 */
  steps: number[]
  /** exec_config = 生效执行配置行的映射 / request_override = 本次请求的临时调整;
   *  缺口为 null */
  source: 'exec_config' | 'request_override' | null
  /** 只有调整过的行带:调整前执行配置里的原条目(null = 原来是缺口) */
  originalIdentity?: string | null
  /** 孤立差异造成的缺口带 override_orphaned */
  reason?: string
  account: { id: number; username: string; envId: number | null; isDefault: boolean | null } | null
}

export interface SuiteUnitContext {
  ref: string
  scenarioId: string
  name: string
  /** 前置 / 主体 / 后置 */
  role: 'before' | 'main' | 'after'
  /** 执行标签 {environmentId, environmentSource};没有 ③ 层为空对象、混拼为 null */
  env: { environmentId: number; environmentSource: string | null } | Record<string, never> | null
  credentialSource: 'personal' | 'project'
  execConfigId: number | null
  execConfigSource: 'scheme' | 'personal' | 'project' | 'project_default' | null
  /** 该单元生效配置的圈定集(临时调整不得越过它) */
  circled: string[]
  participants: SuiteUnitParticipant[]
  /** 参与者缺口 [{key, display, service, label, reason?}] */
  gaps: Array<{ key: string; display: string; service: string; label: string; reason?: string }>
  /** 这一单元没取到账户的声明名(校验走到取用那一步才有) */
  missingAuths: string[]
  /** 这一单元的领域结论(码与派发面相同,带定位明细);没有 = null */
  error: { code: string; message: string; [key: string]: unknown } | null
}

/** 预检条目(第 3 步 /suites/{id}/validate)。 */
export interface ValidateItem {
  level: 'error' | 'warn' | 'ok'
  code: string
  message: string
  units?: string[]
  refs?: string[]
  /** unit = 可直达单元改选;map = 同名输入需改名。 */
  action?: string
}

export interface SuiteValidationScope {
  only?: string[]
  toNode?: string
  rerunExecutionId?: number
}

export interface ValidateOut {
  memberSources?: {
    scenarioId: string
    name: string
    schemeId: string
    execConfigId: number | null
    execConfigSource: SuiteUnitContext['execConfigSource']
    credentialSource: 'personal' | 'project'
    configError: boolean
  }[]
  rerun?: {
    inputCredential?: string
    suiteRev: number
    executionId: number
    only: string[]
    originalCredentialSource: 'personal' | 'project'
    currentCredentialSource: 'personal' | 'project' | null
  }
  /** P1-04:首发预检凭据(编排模式、通过时回包)—— 发起原样带回
   * (X-Suite-Precheck + expectedRev),服务端核对不一致 409。 */
  launch?: {
    inputCredential: string
    suiteRev: number
  }
  ok: boolean
  mode: string
  unitCount: number
  estimatedRuns: number
  runCap: number
  gates: number
  degraded: boolean
  inFlight: { batchId: string } | null
  items: ValidateItem[]
  /** 逐单元的生效明细(第五步 5-3):校验与发起认同一份调整时回传;旧后端
   *  / 旧缓存缺键 = 没有明细,读的一方按空处理。 */
  units?: SuiteUnitContext[]
}

export interface SuiteLookupItem {
  suiteId: number
  name: string
  memberCount: number
  ownerName: string
}

/** 跨项目聚合面(§5.1;S7.0 口径):private = 我的私有空间内容,
 *  public = 公共库页,mine = 我创建的镜头。UPC M4 切片 12(D6):项目
 *  镜头不再收 ``projectId`` —— 走 :func:`listProjectSuites`(路径 =
 *  唯一归属,再带 422 指路)。 */
export async function listSuites(params?: {
  scope?: 'private' | 'mine' | 'all'
  visibility?: 'public'
  /** 服务端搜索(name/description 子串,大小写不敏感) */
  q?: string
  /** 运行模式过滤(aggregate/chain/fanout/compose) */
  mode?: string
  page?: number
  page_size?: number
}): Promise<SuitePage> {
  const { data } = await http.get<SuitePage>('/suites', { params })
  return data
}

/** 项目镜头列表(切片 12):scope 被路径钉死为项目域;搜索/模式/分页
 *  与全局列表同一实现。 */
export async function listProjectSuites(
  projectId: number, params?: {
    q?: string
    mode?: string
    page?: number
    page_size?: number
  },
): Promise<SuitePage> {
  const { data } = await http.get<SuitePage>(
    `/projects/${projectId}/suites`, { params })
  return data
}

/** name 省略 = 创建草稿(服务端生成不重名草稿名,画布首次拖入口径)。
 *  缺省归属 = 创建者默认私有空间(§4 契约规则)。 */
export async function createSuite(body: {
  name?: string
  description?: string
}): Promise<SuiteSummary> {
  const { data } = await http.post<SuiteSummary>('/suites', body)
  return data
}

/** 项目内新建(切片 12:归属 = 路径项目,三 kind 统一门)。 */
export async function createProjectSuite(
  projectId: number, body: { name?: string; description?: string } = {},
): Promise<SuiteSummary> {
  const { data } = await http.post<SuiteSummary>(
    `/projects/${projectId}/suites`, body)
  return data
}

export async function getSuite(suiteId: number): Promise<SuiteDetail> {
  const { data } = await http.get<SuiteDetail>(`/suites/${suiteId}`)
  return data
}

export async function patchSuite(
  suiteId: number, body: { name?: string; description?: string; clearDraft?: boolean },
): Promise<SuiteSummary> {
  const { data } = await http.patch<SuiteSummary>(`/suites/${suiteId}`, body)
  return data
}

export async function deleteSuite(suiteId: number): Promise<void> {
  await http.delete(`/suites/${suiteId}`)
}

/** 整体保存(重构方案):模式、成员及顺序、编排配置一次落库;rev 乐观锁。 */
export async function putSuiteComposition(
  suiteId: number, body: CompositionBody,
): Promise<SuiteDetail> {
  const { data } = await http.put<SuiteDetail>(
    `/suites/${suiteId}/composition`, body)
  return data
}

export async function addSuiteMembers(
  suiteId: number, scenarioIds: string[],
): Promise<SuiteDetail> {
  const { data } = await http.post<SuiteDetail>(
    `/suites/${suiteId}/members`,
    { scenarioIds })
  return data
}

/** 运行控制的请求体(与后端 _SuiteRunIn 同形)。 */
export interface SuiteRunControl {
  /** 试跑选中段(单元 ref;所选单元 + 其上游) */
  only?: string[]
  /** 串联只跑到某一步 */
  toNode?: string
  credentialSource?: 'personal' | 'project'
  /** 请求级显式执行配置(评审 P1-01 修):编排并进全图、聚合随各成员请求
   *  下发,预检同一个字段 —— 校验认了它,结论才是带着这份选择发起会得到的
   *  那个。缺省 = 默认链(各单元/成员的项目默认行)。 */
  execConfigId?: number
  /** 逐单元的请求级临时调整(第五步 5-3,Q08):键的约定与 only 相同 ——
   *  编排模式按单元 ref(before / main / after 都认)、聚合模式按 main 成员的
   *  scenarioId。与发起、校验同一份解析;不认识的键 422 点名。 */
  participantOverrides?: Record<string, ParticipantOverride[]> | null
}

/** 运行控制:发起时带预检凭据(P1-04,编排模式)→ 服务端按实际输入
 * 核对,变了 409 precheck_input_changed;不带 = 旧客户端兼容路径。 */
export interface SuiteLaunchPrecheck {
  suiteRev: number
  inputCredential: string
}

/** 运行(模式分流):聚合 → SuiteRunResult(批次);编排 → SuiteOrchRunResult。
 * control:only = 试跑选中段(单元 ref);toNode = 串联只跑到某一步;
 * precheck = 首发预检凭据(P1-04:X-Suite-Precheck + expectedRev)。 */
export async function runSuite(
  suiteId: number, control?: SuiteRunControl, precheck?: SuiteLaunchPrecheck,
): Promise<SuiteRunResult | SuiteOrchRunResult> {
  const { data } = await http.post<SuiteRunResult | SuiteOrchRunResult>(
    `/suites/${suiteId}/run`, control ?? {}, {
      ...(precheck ? {
        params: { expectedRev: precheck.suiteRev },
        headers: { 'X-Suite-Precheck': precheck.inputCredential },
      } : {}),
    })
  return data
}

/** 该 Suite 的历次运行(只含本人发起,不变量 2):聚合按批次归并、编排逐条。 */
export async function listSuiteRuns(suiteId: number): Promise<SuiteRunItem[]> {
  const { data } = await http.get<{ items: SuiteRunItem[]; total: number }>(
    `/suites/${suiteId}/runs`)
  return data.items
}

/** 只重跑某次编排执行里失败的单元(control.only 指向失败单元)。首发时带过的
 *  逐单元临时调整随重跑回放(第五步 5-3),这里不带请求体。 */
export async function rerunFailedUnits(
  suiteId: number, executionId: number, expectedRev: number, inputCredential: string,
): Promise<SuiteOrchRunResult> {
  const { data } = await http.post<SuiteOrchRunResult>(
    `/suites/${suiteId}/runs/${executionId}/rerun-failed`, undefined,
    { params: { expectedRev }, headers: { 'X-Suite-Precheck': inputCredential } })
  return data
}

/** 不入队的预检(第 3 步):服务端权威结论(执行器编译 + 逐成员
 *  _precheck_one + 认证别名 + 在途)。``participantOverrides`` 与发起是同一个
 *  字段(第五步 5-3):校验认了它,结论才是带着这份调整发起会得到的那个;
 *  ``execConfigId`` 同款(评审 P1-01 修,聚合与编排都随预检下发/并进);
 *  编排模式的回包带逐单元的生效明细(``units``)。 */
export async function validateSuite(
  suiteId: number, credentialSource?: 'personal' | 'project',
  participantOverrides?: Record<string, ParticipantOverride[]>,
  scope?: SuiteValidationScope,
  execConfigId?: number,
): Promise<ValidateOut> {
  const body = {
    ...scope,
    ...(participantOverrides ? { participantOverrides } : {}),
    ...(execConfigId != null ? { execConfigId } : {}),
  }
  const { data } = await http.post<ValidateOut>(
    `/suites/${suiteId}/validate`,
    Object.keys(body).length ? body : null,
    { params: credentialSource ? { credentialSource } : {} })
  return data
}

/** 复制场景集(深拷贝为接收人名下的 Suite,含编排配置重映射;成员场景随
 *  副本落同一个目标项目)。``targetProjectId`` 缺省 = 我的默认私有空间;
 *  显式指定时过目标项目的创建门(与场景复制同一口径):我在目标项目没有
 *  创建权 → 403 behavior_forbidden,公共库 → 422,不可见的项目 → 404。 */
export async function forkPublicSuite(
  suiteId: number, targetProjectId?: number,
): Promise<{ suiteId: number; suiteName: string; memberCount: number; mode: string }> {
  const { data } = await http.post(`/suites/${suiteId}/fork`,
    targetProjectId != null ? { targetProjectId } : {})
  return data
}

/** 场景反查所属 suite(§9)。 */
export async function suitesOfScenario(
  scenarioId: string,
): Promise<SuiteLookupItem[]> {
  const { data } = await http.get<SuiteLookupItem[]>(
    `/scenarios/${encodeURIComponent(scenarioId)}/suites`)
  return data
}

/** P2 §7.9:suite 发布(级联发布未发布成员,回执 publishedMembers)。 */
export async function postSuitePublish(
  suiteId: number,
): Promise<SuiteSummary & { publishedMembers?: string[] }> {
  const { data } = await http.post(`/suites/${suiteId}/publish`)
  return data
}

/** P2 §7.9:suite 下架(成员 public 状态独立保留)。 */
export async function deleteSuitePublish(
  suiteId: number,
): Promise<SuiteSummary> {
  const { data } = await http.delete(`/suites/${suiteId}/publish`)
  return data
}

/** 从错误对象取 409/422 detail(冲突/上限/跨区的机器面)。
 *
 * 真实链路:响应拦截器已把 axios 错误统一换成 ``ApiError``,原始
 * ``err.response`` 不再外泄 —— detail 从 ``e.detail`` 读(http.ts
 * normalizeError 对 dict detail 全量透传)。手搓
 * ``{response:{data}}``(单测/非拦截器来源)保持兼容。 */
export function suiteErrDetail(e: unknown): {
  code?: string; message?: string; [k: string]: unknown
} | null {
  if (e instanceof ApiError) {
    return (e.detail ?? null) as {
      code?: string; message?: string; [k: string]: unknown
    } | null
  }
  const resp = (e as { response?: { status?: number; data?: unknown } })
    ?.response
  if (resp && typeof resp.data === 'object' && resp.data !== null) {
    return resp.data as Record<string, unknown>
  }
  return null
}
