/**
 * api/scenario-composer.ts — 场景编排 API client
 *
 * 提供 scenarios / data-sets 两个领域的 REST 调用。
 * 请求路径对齐 Plate V3.2 的资源命名（snake_case + s 复数）。
 * Case 层已解散 — RunRequest 即执行配方,直接挂 scenario。
 */
import http from '@/api/http'
import type { AxiosResponse } from 'axios'
import { sanitizeEndpointFull } from '@/utils/declarations'
import type {
  Scenario, ScenarioOptionsPage, ScenarioPage,
  ScenarioDraft, DataSet, DataSetDraft, DataSetSummary,
} from '@/types/scenario-composer'
import type {
  EndpointFullView, StrategyKindView, StrategyKindDetailView,
} from '@/types/plate'
import type { RunOptions } from '@/types/m2'
import type { ParticipantOverride } from './runs'

// ── scenarios ────────────────────────────────────────────────
/** 列表筛选参数(M1 服务端化):多值维度收逗号联合字符串(与后端口径
 *  一致:system/tag=OR 携带,module/author/priority=精确命中其一)。
 *  UPC M4 切片 12(D6):跨项目聚合面不再收 ``projectId`` —— 项目镜头
 *  走 :func:`listProjectScenarios`(路径 = 唯一归属)。 */
export interface ScenarioListParams {
  q?: string
  system?: string
  module?: string
  priority?: string
  tag?: string
  author?: string
  visibility?: 'public' | 'private'
  /** S7.0 口径:private = 我的私有空间内容(「我的场景」);
   *  all = 现行可见性上限(三区:自己的私有 + 我的项目 + 公共)。 */
  scope?: 'private' | 'mine' | 'all'
  updatedWithin?: '24h' | '7d' | '30d'
  /** 关注页/关注卡数据源(store 退位后 ?starred=true 服务端过滤)。 */
  starred?: boolean
  page?: number
  page_size?: number
}

export async function listScenarios(
  params: ScenarioListParams,
): Promise<ScenarioPage> {
  const { data } = await http.get<ScenarioPage>('/scenarios', { params })
  return data
}

/** 项目镜头列表(切片 12:全筛选面与全局同一实现,项目域由路径钉死
 *  —— 检索/starred/按 Suite 反查/多值维度全下推,FilterPopover 项目
 *  口径不再降级)。 */
export async function listProjectScenarios(
  projectId: number, params: Omit<ScenarioListParams, 'scope' | 'visibility'>,
): Promise<ScenarioPage> {
  const { data } = await http.get<ScenarioPage>(
    `/projects/${projectId}/scenarios`, { params })
  return data
}

// ── facets(五维可选值+计数,M3)─────────────────────────────────
/** priorities 的 value 是数字,其余维度是字符串。 */
export type ScenarioFacetValue = { value: string | number; count: number }
export interface ScenarioFacets {
  modules: ScenarioFacetValue[]
  systems: ScenarioFacetValue[]
  tags: ScenarioFacetValue[]
  authors: ScenarioFacetValue[]
  priorities: ScenarioFacetValue[]
}

/** M5 bulk 信号(债 12):关注页每对象 2 请求的 N+1 消除。 */
export interface ScenarioSignal {
  trend: string[]
  /** W21:与 trend 同序的修订钉定签名(null = 该次未钉)——切换点标记 */
  trendPins?: (string | null)[]
  lastRun: { status: string; at: string | null } | null
  schemeCount: number
  defaultSchemeName: string | null
}

export async function fetchScenarioSignals(ids: string[]): Promise<
  Record<string, ScenarioSignal>
> {
  const { data } = await http.get<{ signals: Record<string, ScenarioSignal> }>(
    '/scenarios/signals', { params: { ids: ids.join(',') } })
  return data.signals
}

/** GET /scenarios/facets — FilterPopover 维度可选值的服务端数据源
 *  (GROUP BY 聚合,替代「当前页 uniq 池」的 M1 过渡形态)。 */
export async function fetchScenarioFacets(params: {
  q?: string
  visibility?: 'public' | 'private'
  /** 浏览镜头(§5.1)。注意:facets 端点只收 mine|all —— 端点从未实现
   *  列表的 private 口径,传 private 恒 422(facets-scope-mismatch 登记
   *  的坑面,类型面收窄到端点词表,防止再误用)。 */
  scope?: 'mine' | 'all'
}): Promise<ScenarioFacets> {
  const { data } = await http.get<ScenarioFacets>('/scenarios/facets', { params })
  return data
}

/** 项目口径 facets(切片 12 新增面,与列表同源实现):行集收敛到
 *  路径项目,读门 = 项目可见(404 not_found)。 */
export async function fetchProjectScenarioFacets(
  projectId: number, q?: string,
): Promise<ScenarioFacets> {
  const { data } = await http.get<ScenarioFacets>(
    `/projects/${projectId}/scenarios/facets`, { params: { q } })
  return data
}

/** ``?fields=options`` 轻量形态:选择器与名称映射(Runner picker /
 *  OpConstructDialog / 台账场景名),砍掉「为拿名字拉全量场景表」。 */
export async function listScenarioOptions(params?: {
  page?: number
  page_size?: number
  /** G2:选择器检索下推(场景过百后第 101 条仍可选到;吃 trgm)。 */
  q?: string
  /** 浏览镜头(§5.1):选择器只列自己创建的(Runner 的 member 分支)。 */
  scope?: 'mine' | 'all'
}): Promise<ScenarioOptionsPage> {
  const { data } = await http.get<ScenarioOptionsPage>('/scenarios', {
    params: { ...(params ?? {}), fields: 'options' },
  })
  return data
}

export async function getScenario(scenarioId: string): Promise<Scenario> {
  const { data } = await http.get<Scenario>(`/scenarios/${enc(scenarioId)}`)
  return data
}

// ── URL encoding policy ──────────────────────────────────────────
// ids ride real path segments, so encodeURI (keeps "/") —
// raw interpolation breaks on spaces / non-ASCII ids.
function enc(id: string): string {
  return encodeURI(id)
}

export async function getScenarioDraft(scenarioId: string): Promise<ScenarioDraft> {
  const { data } = await http.get<ScenarioDraft>(`/scenarios/${enc(scenarioId)}/draft`)
  return data
}

/** 新建场景(缺省归属面):落创建者默认私有空间(§4 契约规则)。 */
export async function createScenario(
  draft: ScenarioDraft,
): Promise<SaveScenarioResult> {
  const r = await http.post<Scenario>('/scenarios', draft)
  return {
    scenario: r.data,
    identityWarnings: identityWarningsOf(r),
    baseWarnings: identityBaseWarningsOf(r),
    serviceWarnings: serviceWarningsOf(r),
  }
}

/** 项目内新建场景(切片 12:归属 = 路径项目;三 kind 统一门)。 */
export async function createProjectScenario(
  projectId: number, draft: ScenarioDraft,
): Promise<SaveScenarioResult> {
  const r = await http.post<Scenario>(
    `/projects/${projectId}/scenarios`, draft)
  return {
    scenario: r.data,
    identityWarnings: identityWarningsOf(r),
    baseWarnings: identityBaseWarningsOf(r),
    serviceWarnings: serviceWarningsOf(r),
  }
}

export async function updateScenario(
  scenarioId: string, draft: ScenarioDraft,
): Promise<SaveScenarioResult> {
  const r = await http.put<Scenario>(`/scenarios/${enc(scenarioId)}`, draft)
  return {
    scenario: r.data,
    identityWarnings: identityWarningsOf(r),
    baseWarnings: identityBaseWarningsOf(r),
    serviceWarnings: serviceWarningsOf(r),
  }
}

// ── 保存结果(凭证治理 2c + 阶段 3 同 base)───────────────────────
/** 声明侧同 base 违规行(阶段 3;X-Identity-Base-Warnings 头 refs)。 */
export interface IdentityBaseRef {
  /** definition.steps 下标 */
  index: number
  service: string
  identity: string
  identityBase: string
  serviceBase: string
}

/** 保存链结果:scenario + 登记闸 audit 态的未登记引用清单。 */
export interface SaveScenarioResult {
  scenario: Scenario
  /** 决策 1 保存闸 audit 态(REGISTRY_ONLY_IDENTITIES=audit):
   *  X-Identity-Warnings 头(JSON {code, identities})点名未登记引用
   *  —— 保存已放行,黄条提示;enforce 态保存直接 422 到不了这。 */
  identityWarnings: string[]
  /** 声明侧同 base 闸 audit 态(阶段 3):X-Identity-Base-Warnings 头
   *  (JSON {code, refs})点名跨 base 引用;enforce 态 422 到不了这。 */
  baseWarnings: IdentityBaseRef[]
  /** 服务引用注册化 audit 态(架构终态):X-Service-Warnings 头
   *  (JSON {unregistered, declaredUrls})—— 未注册键 + 待迁移声明;
   *  enforce 态 422 到不了这。 */
  serviceWarnings: ServiceRefWarnings
}

/** 服务引用闸 audit 载体(架构终态 2026-11-21)。 */
export interface ServiceRefWarnings {
  /** 步骤引用但不在注册域(主档 ∪ 条目表)的键。 */
  unregistered: string[]
  /** 带 authored URL 的引用键(② 层退役的迁移对象)。 */
  declaredUrls: string[]
}

/** X-Identity-Warnings 头解析(缺头/坏 JSON → 空数组,保守不吵)。
 *  axios 响应头经 AxiosHeaders 大小写不敏感存取。 */
function identityWarningsOf(r: AxiosResponse<Scenario>): string[] {
  const raw: unknown = r.headers?.['x-identity-warnings']
  if (typeof raw !== 'string' || !raw) return []
  try {
    const parsed = JSON.parse(raw) as { identities?: unknown }
    return Array.isArray(parsed.identities)
      ? parsed.identities.filter((x): x is string => typeof x === 'string')
      : []
  } catch {
    return []
  }
}

/** X-Identity-Base-Warnings 头解析(阶段 3;缺头/坏 JSON/形状漂移 →
 *  空数组,保守不吵 —— 与 identityWarningsOf 同口径)。 */
/** X-Service-Warnings 头解析(缺头/坏 JSON → 空载体,保守不吵)。 */
function serviceWarningsOf(r: AxiosResponse<Scenario>): ServiceRefWarnings {
  const empty: ServiceRefWarnings = { unregistered: [], declaredUrls: [] }
  const raw: unknown = r.headers?.['x-service-warnings']
  if (typeof raw !== 'string' || !raw) return empty
  try {
    const parsed = JSON.parse(raw) as {
      unregistered?: unknown; declaredUrls?: unknown
    }
    return {
      unregistered: Array.isArray(parsed.unregistered)
        ? parsed.unregistered.filter(
            (x): x is string => typeof x === 'string') : [],
      declaredUrls: Array.isArray(parsed.declaredUrls)
        ? parsed.declaredUrls.filter(
            (x): x is string => typeof x === 'string') : [],
    }
  } catch {
    return empty
  }
}

// ── 服务引用解析预览(架构终态;场景 = 纯引用容器)───────────────
export interface ServiceResolutionEntry {
  identityEntry: { aliasName: string; refMode: string; refUsername: string; envId: number } | null
  instance: { loginUrl: string; line: string } | null
  key: string
  registered: boolean
  base: string
  system: string
  urls: Array<{ envId: number; envName: string; url: string }>
  currentUrl: string | null
  gap: boolean
  /** 步骤引用计数(0 = 仅 scope 预选,未挂步骤) */
  stepRefs: number
}

export interface ServiceResolution {
  environment: { envId: number; source: string; envName: string } | null
  envMixed: string[] | null
  services: ServiceResolutionEntry[]
}

/** GET /scenarios/{id}/service-resolution(只读:标签链 + 逐键注册
 *  事实/身份面/实例/逐环境地址/缺口)。 */
export function getServiceResolution(
  scenarioId: string,
): Promise<ServiceResolution> {
  return http.get<ServiceResolution>(
    `/scenarios/${enc(scenarioId)}/service-resolution`)
    .then((r) => r.data)
}

function identityBaseWarningsOf(r: AxiosResponse<Scenario>): IdentityBaseRef[] {
  const raw: unknown = r.headers?.['x-identity-base-warnings']
  if (typeof raw !== 'string' || !raw) return []
  try {
    const parsed = JSON.parse(raw) as { refs?: unknown }
    if (!Array.isArray(parsed.refs)) return []
    return parsed.refs.filter(
      (x): x is IdentityBaseRef =>
        !!x && typeof x === 'object' && typeof (x as IdentityBaseRef).identity === 'string')
  } catch {
    return []
  }
}

export async function deleteScenario(scenarioId: string): Promise<void> {
  await http.delete(`/scenarios/${enc(scenarioId)}`)
}

export async function starScenario(
  scenarioId: string, starred: boolean,
): Promise<void> {
  await http.post(`/scenarios/${enc(scenarioId)}/star`, { starred })
}

// ── 发布 / 下架 / 复制(P1:取代 V1 公共库能力)─────────────────
export async function publishScenario(scenarioId: string): Promise<Scenario> {
  const { data } = await http.post<Scenario>(`/scenarios/${enc(scenarioId)}/publish`)
  return data
}

/** S1-e:转移公共副本维护者(维护者本人 ∨ Admin+) */
export async function transferScenario(
  scenarioId: string, toUserId: number,
): Promise<{ transferredTo: number }> {
  const { data } = await http.post<{ transferredTo: number }>(
    `/scenarios/${enc(scenarioId)}/transfer`, { toUserId })
  return data
}

export async function unpublishScenario(scenarioId: string): Promise<Scenario> {
  const { data } = await http.post<Scenario>(`/scenarios/${enc(scenarioId)}/unpublish`)
  return data
}

/** D5 项目作用域复制(切片 12:「复制到我的」全局面退役):路径项目
 *  = 源归属;目标由 ``targetProjectId`` 显式指定(缺省 422 ——「复制到
 *  我的」传默认私有空间 id)。带 ``name`` = 另存为,目标项目域重名 →
 *  409 code='name_taken',ApiError.detail.suggestion 为计数后缀建议。 */
export async function copyProjectScenario(
  projectId: number, scenarioId: string,
  opts: { name?: string; targetProjectId: number },
): Promise<Scenario> {
  const { data } = await http.post<Scenario>(
    `/projects/${projectId}/scenarios/${enc(scenarioId)}/copy`, {
      targetProjectId: opts.targetProjectId,
      ...(opts.name ? { name: opts.name } : {}),
    })
  return data
}

// ── data-sets ─────────────────────────────────────────────────
export async function listDataSets(params: {
  scenarioId?: string;
}): Promise<DataSetSummary[]> {
  const { data } = await http.get<DataSetSummary[]>('/data-sets', { params })
  return data
}

export async function getDataSet(datasetId: string): Promise<DataSet> {
  const { data } = await http.get<DataSet>(`/data-sets/${enc(datasetId)}`)
  return data
}

export async function createDataSet(
  scenarioId: string, draft: DataSetDraft,
): Promise<DataSet> {
  const { data } = await http.post<DataSet>(`/scenarios/${enc(scenarioId)}/data-sets`, draft)
  return data
}

export async function updateDataSet(
  datasetId: string, draft: DataSetDraft,
): Promise<DataSet> {
  const { data } = await http.put<DataSet>(`/data-sets/${enc(datasetId)}`, draft)
  return data
}

export async function deleteDataSet(datasetId: string): Promise<void> {
  await http.delete(`/data-sets/${enc(datasetId)}`)
}

// ── run ────────────────────────────────────────────────────────
/** service → {alias} 绑定(authz M2a S6「别名瘦身」):语义 = 「服务键 →
 *  用哪个别名」(如 fin → fin-maker)。旧 url/authAlias 字段已退役
 *  (后端 422 binding_field_retired);选中的别名须已登记且 baseService
 *  与服务键同基(422/409 binding_alias_unknown / binding_alias_mismatch)。
 *  地址不再按运行选择 — 由执行环境的部署表给出。 */
export interface ServiceBinding {
  alias?: string
}

/** 行级数据集选择(spec v3 §4):datasetId + rowIndexes(0-based,与编辑器
 *  行号一致;缺省/空 = 整库)。RunRequest/SchemeV2 的权威选择键;
 *  旧 dataSetIds 保留为兼容读(两键同发本键优先)。 */
export interface DataSetSelection {
  datasetId: string
  rowIndexes?: number[]
}

/** 运行方案覆盖层:按方案导出(spec §8)— POST /scenarios/preview-plate
 *  的 overlay wire 形状,与后端 ExportOverlay 同形。仅 serviceBindings:
 *  dataSetIds 有意不收(导出是场景级产物,行级展开是非目标)。 */
export interface RunOverlay {
  serviceBindings?: Record<string, ServiceBinding>
}

/** 执行配方(recipe):Case 层解散后 RunRequest 即配方本身,直接挂 scenario */
export interface RunRequest {
  expectedResourceVersion?: string
  /** 新版交互契约标记(改造计划 S05,2026-12-29 用户裁决 ①):"v2" = 跟随
   *  项目默认时也按显式语义换用,来源仍报 project_default;不带 = 旧规则。
   *  四个请求面同一个字段;由 utils/run-precheck 的 execChoiceToRequest 统一
   *  并入(utils/exec-contract 的开关控制)。令牌面禁带(422);临时调用 /
   *  编排图携带 422 exec_config_invalid。 */
  execConfigContract?: 'v2'
  /** v2 发起的预检证据(用户裁决 ②):预检回包里的 scenarioRevision 与
   *  inputCredential 原样带回,服务端按实际派发输入逐项复核,变了 409
   *  precheck_input_changed;缺一 422 precheck_evidence_missing;凭据签名 /
   *  主体不对 422 precheck_input_invalid。两样一起带(utils/exec-contract 的
   *  evidenceFields),令牌面禁带。 */
  expectedScenarioRevision?: number
  inputCredential?: string
  scenarioId: string
  /** 执行指令(M2 RunOptions 生成物形状,W19):stepTo/nRuns/parallel/
   *  debug 四个顶层平铺键退役,统一收进 runOptions(内层键 snake_case,
   *  与 RunScheme.options、执行器 POST /runs options 同形) */
  runOptions?: RunOptions | null
  /** 溯源(方案工作台阶段③,Task 1 后端已接受):本次执行按哪个方案发起 —
   *  默认/自建两态都带(wire camelCase) */
  schemeId?: string
  schemeName?: string
  /** D12:空数组合法 = 基线执行(一个隐式空覆盖行);非空 = 选中数据集 */
  dataSetIds: string[]
  /** 行级数据集选择(spec v3 §4)— 权威键;两键同发时本键优先,
   *  dataSetIds 忽略(兼容读保留) */
  dataSetSelection?: DataSetSelection[]
  /** 断言注入条目(spec v2 §5):异常组 — 跑在基线上,与数据集行并列生成
   *  case;缺省 = 不注入。引擎侧展开由后续任务接入。 */
  injectionEntryIds?: string[]
  /** service → {alias} 绑定(authz M2a S6):注入清单 = 模板扫描(steps 里
   *  的 ${auth.*} 引用)∪ 步骤服务的身份条目;地址由执行环境的部署表
   *  给出。旧 auths/injectCredentials/prefix/mergePolicy 与绑定
   *  authAlias/url 已退役(spec §6 / M2a S6) */
  serviceBindings?: Record<string, ServiceBinding>
  /** 批次键(执行设计 §1.2):执行器队列逐条顺序发起时共用;纯归并键,
   *  不参与分发语义 — 每条仍是独立 execution。单条发起不传。 */
  batchId?: string
  /** 多方案逐条对账键，重试同一请求时复用。 */
  clientRef?: string
  /** §8.2(ADR-0003 #21):显式 environmentId 全链不承载(发送
   *  被后端静默忽略)—— 执行标签按 身份 > 项目默认 > 平台默认 自动解析 */
  /** C5(P3-05):suite 编排执行 — 非空时走 graph 链(单元=平台场景);
   *  横切面 gates/checks(D-6 保留)与乘法在此声明 */
  graph?: GraphSpec
  /** authz M2a S8:凭证来源 — 'personal'(缺省)= 个人账户池;
   *  'project' = 场景所属普通项目的项目凭证(须是项目成员;suite
   *  编排与令牌调用不支持) */
  credentialSource?: 'personal' | 'project'
  /** 执行配置分层②:显式选定的执行配置 —— 那一行的条目绑定换池取用、
   *  carry 覆盖与圈定都生效。缺省 = 项目默认行(绑定不自动换用,carry
   *  覆盖与圈定来自该行);没有项目默认行 = 不带配置;个人默认行只用于
   *  界面预选、不参与后端解析。环境不由配置指定,按生效身份的标签解析
   *  (§8.2)。JWT 手动、令牌与临时调用都可携带(0072 起全入口生效):
   *  个人行须属本人、项目行须属场景所在项目且有执行面,否则 404;编排
   *  (graph)显式携带 → 409 */
  execConfigId?: number
  /** Q04:「跟随项目默认」—— 方案固定了执行配置也不用,按场景所属项目的
   *  默认行解析。缺省 = 请求显式 > 方案固定 > 项目默认(规则只在后端解析器
   *  一处);与 execConfigId 同发 422 exec_config_invalid */
  execConfigMode?: 'project_default'
  /** 方案版本校验(2026-12-16 第五份评审):调用方看到的方案 revision。
   *  带了就与库里的当前版本比,不一致 409 scheme_revision_conflict(带
   *  expectedRevision / currentRevision);不带 = 不校验(旧客户端兼容)。
   *  raw 裸配方与重跑回放不参与。执行器的预检、生效预览、发起三处带
   *  同一个值 —— 入队快照锁得住随请求下发的绑定与参数,锁不住账户组合
   *  (派发时按方案现读),窗口只能由服务端在读取处判定。2026-12-17 第六份
   *  评审:版本 = 实体 + 修订,与 expectedSchemeUid 成对(只带一样后端 422) */
  expectedRevision?: number
  /** 调用方看到的方案实体(schemeUid,库生成、删除重建必不同)。方案编号取
   *  最小未用(删了会被复用)、修订从 1 起 —— 只比修订,「删除后同号同版重建」
   *  会被放行;与 expectedRevision 一起确认「还是不是那一个方案」 */
  expectedSchemeUid?: string
  /** 请求级的临时调整(第三步第三片,Q05;台账 §3.152):[{key, service,
   *  identity}] —— 场景声明的某个「参与者 × 服务」这一次用哪个身份条目。
   *  并进执行配置的参与者映射后走同一道门,派发时随换算表冻结;随发起
   *  清除、不改执行配置。缺省不带。JWT 手动发起专属:令牌携带 422
   *  inbound_field_not_allowed;编排图 / 临时调用携带 409
   *  participant_overrides_unsupported */
  participantOverrides?: ParticipantOverride[]
}

// ── C5(P3-05):suite 编排执行规格 ──────────────────────────────

export interface GraphUnitSpec {
  ref: string
  scenarioId: string
  needs?: string[]
  shared?: string | null
  inputs?: Record<string, unknown>
  repeat?: number
  nRuns?: number
  injectionEntryIds?: string[]
  /** 与后端 GraphUnitSpec.serviceBindings 同形(dict[str, ServiceBinding],
   *  字符串别名后端 422 —— 与 RunRequest 顶层同一契约) */
  serviceBindings?: Record<string, ServiceBinding>
  /** 逐单元的请求级临时调整(第五步 5-3,Q08):这一个单元里「参与者 × 服务」
   *  这一次用哪个身份条目,形状与 RunRequest 顶层的那一份相同;units / before /
   *  after 各自带各自的。并进该单元生效执行配置的参与者映射之后取用、账户
   *  都按最终身份;非法 409 participant_override_invalid 并带 unit。 */
  participantOverrides?: ParticipantOverride[] | null
}

export interface GateSpec {
  /** pass_rate(0-1) / fail_count / total / avg_duration_ms / max_duration_ms */
  metric: 'pass_rate' | 'fail_count' | 'total' | 'avg_duration_ms' | 'max_duration_ms'
  op: 'eq' | 'ne' | 'gt' | 'gte' | 'lt' | 'lte'
  value: number
}

export interface CheckSpec {
  on: { refs?: string[]; tags?: string[]; bracket?: 'before' | 'after' | 'main' }
  strategy: Record<string, unknown>
}

export interface GraphSpec {
  mode: 'aggregate' | 'compose' | 'fanout' | 'chain'
  units: GraphUnitSpec[]
  before?: GraphUnitSpec[]
  after?: GraphUnitSpec[]
  parallel?: number
  nRuns?: number
  gates?: GateSpec[]
  checks?: CheckSpec[]
  /** graph 级服务绑定(单元可覆盖);与后端 GraphSpec.serviceBindings 同形 */
  serviceBindings?: Record<string, ServiceBinding>
}

export interface RunScenarioResult {
  runId: string
  /** Numeric Execution row — the only id with a detail route. */
  executionId?: number
}

export async function runScenario(req: RunRequest): Promise<RunScenarioResult> {
  const { data } = await http.post<RunScenarioResult>('/runs', req)
  return data
}

/** 项目内执行场景(切片 12:路径场景 = 唯一归属;执行能力门 §7,公共
 *  项目 403 capability_forbidden)。``req`` 不带 scenarioId/steps ——
 *  与路径不一致 409、临时调用链 422(后端裁)。 */
export async function executeProjectScenario(
  projectId: number, scenarioId: string,
  req: Omit<RunRequest, 'scenarioId' | 'steps'>,
): Promise<RunScenarioResult> {
  const { data } = await http.post<RunScenarioResult>(
    `/projects/${projectId}/scenarios/${enc(scenarioId)}/execute`, req)
  return data
}

// ── run schemes(工作台新 CRUD,方案唯一读写面)──────────────────
// 旧 PUT /scenarios/{id}/run-schemes 整表替换端点与 orchestration.runSchemes
// sidecar 已随阶段④清理下线(2026-09)。

/** 全默认执行指令(与后端 scheme_store._EMPTY_OPTIONS 同形) */
export const EMPTY_RUN_OPTIONS: RunOptions = {
  step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null,
}

/** 方案 wire 形状(阶段② 新 CRUD;阶段③ RunDialog 切换后统一)。
 *  执行参数自 M10 起收进 ``options``(RunOptions 生成物形状,与
 *  RunRequest.runOptions 同形);旧平铺键 stepTo/nRuns/parallel 与
 *  plugins/logSub 预埋键已随 54c86a05 下线(读不再展开、写不再收)。 */
export interface SchemeV2 {
  schemeId: string
  name: string
  isDefault: boolean
  dataSetIds?: string[]
  dataSetSelection: { datasetId: string; rowIndexes?: number[] }[]
  injectionEntryIds: string[]
  serviceBindings: Record<string, ServiceBinding>
  options: RunOptions
  /** §8.2:方案不携带环境链位(ADR-0003 #21;存量 payload 键后端停读,读侧忽略) */
  /** UPC §20.3(评审三轮 P2-10):修复状态与乐观锁版本 —— 保存随
   *  expectedRevision 显式 CAS,并发保存不再最后写入覆盖 */
  repairStatus?: 'ready' | 'blocked' | null
  /** §20.3 授权投影后的修复原因(只在读面带;blocked 时才有值):后端只给
   *  两个投影码 —— combo_dependency_invalid(通用:不存在 / 无权 / 不可解析)
   *  与 combo_cross_zone(仅当调用者可读目标组合)。只读事实,写回时剥掉
   *  (utils/scheme-workbench.schemeWriteBody)。第三步第四片起工作台有修复入口 */
  repairReason?: string | null
  revision?: number
  /** 不可复用的方案身份(库生成):删除重建 = 新身份,编号与修订都可能相同。
   *  执行器的版本核对带它(2026-12-17 第六份评审);旧后端的读面没有 */
  schemeUid?: string
  /** UPC M2(§16.1)/切片 13:绑定的账户组合(显式列双向映射,组合 v4
   *  方案级绑定;null/缺省 = 解绑)。PUT 是整包替换 —— 保存/重命名/
   *  复制随 wire 整包回传(缺键 = 静默解绑,v4 §4.2「静默丢键」陷阱)。 */
  accountComboId?: number | null
  /** Q04(第三步第二片):方案固定的执行配置(显式列双向映射)。固定了 →
   *  请求不带 execConfigId / execConfigMode 时后端用它的那一行(按「显式
   *  选了它」处理:换用、圈定、carry 都来自它);null/缺省 = 不固定,跟项目
   *  默认行。PUT 是整包替换:保存 / 重命名 / 复制随 wire 整包回传(缺键 =
   *  取消固定)。运行弹窗的选择器据此多一项「跟随方案固定」 */
  execConfigId?: number | null
  /** 兼容分类(改造计划 S10 后端一片,台账 §3.194;只在读面带,按存储值每次重新
   *  识别、不落库):new = 无三类绑定的新方案;compat = 带固定配置 / 组合 / 服务
   *  绑定的旧兼容方案,工作偏好不得未经确认盖过它自己的条件(收敛稿 §3 第 3 条;
   *  界面在 S11)。旧后端的读面没有这个键 = 按 new 看。写回时剥掉(schemeWriteBody) */
  compatKind?: 'new' | 'compat'
  compatReasons?: Array<'pin' | 'combo' | 'bindings' | 'blocked'>
}

/** 方案 → 执行配方:把方案锁定的选择/绑定/执行指令物化成 RunRequest,
 *  供列表页「▶ 执行」直跑(与 RunDialog 装配同源字段,不丢溯源)。 */
export function schemeToRunRequest(scheme: SchemeV2, scenarioId: string): RunRequest {
  return {
    scenarioId,
    schemeId: scheme.schemeId,
    schemeName: scheme.name,
    dataSetIds: scheme.dataSetIds ?? scheme.dataSetSelection.map((d) => d.datasetId),
    dataSetSelection: scheme.dataSetSelection,
    injectionEntryIds: scheme.injectionEntryIds,
    serviceBindings: scheme.serviceBindings,
    runOptions: scheme.options,
  }
}

export async function listRunSchemes(scenarioId: string): Promise<SchemeV2[]> {
  const { data } = await http.get<SchemeV2[]>(`/scenarios/${enc(scenarioId)}/run-schemes`)
  return data
}
/** 新建方案的体(改造计划 S11):新界面的新建**不带旧人员绑定** —— 固定执行配置 /
 *  账户组合 / 服务绑定三样可给可不给。整稿 POST 照旧收它们(旧客户端、与旧方案
 *  「保留兼容」的另存仍带)。 */
export type SchemeCreateBody = Pick<SchemeV2, 'name' | 'dataSetSelection' | 'injectionEntryIds' | 'options'>
  & Partial<Pick<SchemeV2, 'serviceBindings' | 'accountComboId' | 'execConfigId' | 'dataSetIds'>>

export async function createRunScheme(
  scenarioId: string, body: SchemeCreateBody,
): Promise<SchemeV2> {
  const { data } = await http.post<SchemeV2>(
    `/scenarios/${enc(scenarioId)}/run-schemes`, body)
  return data
}
export async function updateRunScheme(
  scenarioId: string, schemeId: string,
  body: Omit<SchemeV2, 'schemeId' | 'isDefault'> & {
    /** 评审三轮 P2-10:可选 CAS;409 = scheme_revision_conflict */
    expectedRevision?: number
  },
): Promise<SchemeV2> {
  const { data } = await http.put<SchemeV2>(
    `/scenarios/${enc(scenarioId)}/run-schemes/${enc(schemeId)}`, body)
  return data
}

/** 新编辑命令的请求体(改造计划 S10 后端一片 `PATCH /scenarios/{id}/run-schemes/{sid}`;
 *  S11 起工作台的保存 / 重命名走这里,台账 §3.194 / §3.202):版本成对必带;开放字段
 *  四选若干,没给的不动。**没有绑定三字段**(固定执行配置 / 账户组合 / 服务绑定)—
 *  带了后端 422 `scheme_edit_binding_forbidden`;改绑定仍走整稿 PUT / 修复命令。
 *  默认方案给了名称、非空数据行或断言注入 → 422 `scheme_edit_default_restricted`。
 *  版本落空 409 `scheme_revision_conflict`(与整稿 PUT / 预检 / 生效预览同码同形)。 */
export interface SchemeEditBody {
  expectedSchemeUid: string
  expectedRevision: number
  name?: string
  dataSetSelection?: SchemeV2['dataSetSelection']
  injectionEntryIds?: string[]
  options?: SchemeV2['options']
}

export async function editRunScheme(
  scenarioId: string, schemeId: string, body: SchemeEditBody,
): Promise<SchemeV2> {
  const { data } = await http.patch<SchemeV2>(
    `/scenarios/${enc(scenarioId)}/run-schemes/${enc(schemeId)}`, body)
  return data
}
export async function deleteRunScheme(
  scenarioId: string, schemeId: string,
): Promise<void> {
  await http.delete(`/scenarios/${enc(scenarioId)}/run-schemes/${enc(schemeId)}`)
}

// ── §20.3 修复命令(blocked → ready 的仅有入口;第三步第四片 P10 起工作台
//    有入口 —— 此前只有后端端点,项目配置的账户组合模块把 blocked 的方案
//    指到这里)────────────────────────────────────────────────────────
// 两个命令都带 expectedRevision(CAS:与库里的当前版本比,不一致 409
// scheme_revision_conflict —— 先刷新方案再重试)。回包 = 方案读面
// (repairStatus 已是 ready、revision 已 +1)。
// 错误码:403 not_owner;404 run_scheme_not_found / account_combo_not_found
// (不可读与不存在不可区分);409 scheme_not_blocked(ready 方案的绑定变更
// 走普通保存)/ project_not_active;422 account_combo_scope_mismatch /
// account_combo_capability_disabled / confirm_reason_required。

export async function rebindSchemeCombo(
  scenarioId: string, schemeId: string,
  body: { comboId: number; expectedRevision: number },
): Promise<SchemeV2> {
  const { data } = await http.post<SchemeV2>(
    `/scenarios/${enc(scenarioId)}/run-schemes/${enc(schemeId)}/rebind-combo`, body)
  return data
}

export async function confirmSchemeNoCombo(
  scenarioId: string, schemeId: string,
  body: { expectedRevision: number; reason: string },
): Promise<SchemeV2> {
  const { data } = await http.post<SchemeV2>(
    `/scenarios/${enc(scenarioId)}/run-schemes/${enc(schemeId)}/confirm-no-combo`, body)
  return data
}

// ── plate /convert 预校验 + 导出 ─────────────────────────────────
export interface PreviewPlateResult {
  ok: boolean
  errors?: Array<{ path: string; message: string }>
  /** Plate /convert  转换后的"可执行"场景结构,导出时直接用它 */
  converted?: Record<string, any> | null
}

/** 预校验/导出转换;overlay(按方案导出,spec §8)不传 → 凭证/服务绑定
 *  零注入,carry 物化无条件(spec §4.3 勘误) */
export async function previewPlateDraft(
  draft: ScenarioDraft, overlay?: RunOverlay,
): Promise<PreviewPlateResult> {
  const { data } = await http.post<PreviewPlateResult>(
    '/scenarios/preview-plate',
    overlay ? { ...draft, overlay } : draft,
  )
  return data
}

// ── endpoint catalog (proxy → Plate /api/endpoint/{id}/full) ────────
//
// 端点契约类型(EndpointFullView / IOFieldBinding / ...)已收敛到 @/types/plate,
// 它是 plate 对外契约的前端完整结构表述;本文件不再重复声明。
// 详见 @/types/plate.ts 头注释。

/** plate `/full` 取数 —— **出口消毒**(裁定 C8b):`/full` 是不可信来源,
 *  `request` 与每个 `response` 的 declarations 在此一次消毒 ⇒ **每一个**消费方
 *  (含不经共享缓存的 `CaseComposerCatalog` 浏览面板)按构造拿到**路径可用性**
 *  干净的声明树(保证范围与边界见 `sanitizeDeclarations`;`children` 形状未归一)。
 *  容器内未发生改动时返回原对象(对干净响应零扰动)。 */
export async function getFullEndpoint(
  endpointId: string, ref?: string,
): Promise<EndpointFullView> {
  const { data } = await http.get<EndpointFullView>(
    `/endpoint-catalog/${encodeURIComponent(endpointId)}/full`,
    { params: ref && ref !== 'working' ? { ref } : {} })
  return sanitizeEndpointFull(data)
}

/** B1 路径推断候选(plate resolve-paths: 响应样本 → JSONPath,数组出下标) */
export interface ResponsePathCandidate {
  path: string
  depth: number
  extracted_by_default: boolean
}

/** 响应样本 → 候选 JSONPath(plate 域 `$.…`)— 策略路径字段点选用 */
export async function resolveResponsePaths(sample: unknown): Promise<ResponsePathCandidate[]> {
  const { data } = await http.post<ResponsePathCandidate[]>(
    '/endpoint-catalog/resolve-paths',
    { response_body_sample: sample },
  )
  return data
}

// ── 字段状态目录:配置编辑校验(2026-09-05 spec §3.5)───────────────

/** 校验裁决:errors 非空 = 拒(合成态树一致性);warnings 仅提示 */
export interface FieldStatesVerdict {
  errors: Array<{ code: string; path: string; message: string }>
  warnings: Array<{ code: string; path: string; message: string }>
}

/**
 * step.field_states 增量 × plate 目录 → 合成态裁决(§3.5)。
 * 编辑器在改字段状态时调用:errors 非空 → 前端门禁拒绝该次写入;
 * warnings(required 落 carry / 备注族进 form / 目录外 stale path)
 * 仅提示。plate 不可达 → 抛错由调用方降级(不阻塞编辑)。
 */
export async function validateEndpointFieldStates(
  endpointId: string,
  fieldStates: Record<string, string>,
): Promise<FieldStatesVerdict> {
  const { data } = await http.post<FieldStatesVerdict>(
    `/endpoint-catalog/${encodeURIComponent(endpointId)}/field-states/validate`,
    { field_states: fieldStates },
  )
  return data
}

// ── strategy catalog (proxy → Plate /api/strategy 语法 dim) ────────
//
// 策略语法(M6 第 8 dim)的引用数据:哪些 kind、每个 kind 哪些字段。
// 只用于"添加策略"的结构渲染,不进 draft —— 策略实例是 StepView.strategy。

// ── 执行器预检(执行设计 §1.6)────────────────────────────────
/** 「这条用例 × 这个方案」预检入参 */
export interface PrecheckItem {
  schemeBatch?: boolean
  scenarioId: string
  /** 方案编号;保留值两个:``"raw"`` = 零方案的裸配方;``"default"``(P06 检查
   *  矩阵,2026-12-26)= 该场景的默认方案,回包的 schemeId 换成真实编号
   *  (常量在 utils/run-precheck 的 DEFAULT_SCHEME_ID) */
  schemeId: string
  /** §8.5:按该执行配置口径预检(换用 slot_map 折进有效身份集合,
   *  与派发同一折叠);缺省 = 项目默认行(同派发) */
  execConfigId?: number
  /** Q04:「跟随项目默认」压过方案固定(RunRequest.execConfigMode 同一个
   *  字段);与 execConfigId 同发 422 */
  execConfigMode?: 'project_default'
  /** 新版交互契约标记(改造计划 S05):与 RunRequest.execConfigContract 同一个
   *  字段 —— 预检带了它,回包才签发 inputCredential(并随标记按显式语义换用
   *  跟随到的项目默认行);不带 = 旧规则、不签发。令牌面不得携带(422)。 */
  execConfigContract?: 'v2'
  /** 2026-12-15 第二轮评审 P1-03:右栏的临时换绑随预检下发,与派发请求
   *  同一份 —— 给了就只认它(空对象 = 明确不带,与派发「只认请求」同款);
   *  缺省 = 不带,后端按方案原值预检。令牌面不得携带(422) */
  serviceBindings?: Record<string, ServiceBinding>
  /** 所选凭证来源(与派发请求同一字段);缺省 = 不带,后端两个池都报 */
  credentialSource?: 'personal' | 'project'
  /** 所选方案的版本(RunRequest.expectedRevision 同一个字段):入队快照里
   *  是第几版就带几 —— 与当前版本不一致时这条判为不可跑,contextError
   *  码 scheme_revision_conflict 并带两边的版本号。与 expectedSchemeUid 成对 */
  expectedRevision?: number
  /** 所选方案的实体(RunRequest.expectedSchemeUid 同一个字段) */
  expectedSchemeUid?: string
  /** 请求级的临时调整(RunRequest.participantOverrides 同一个字段):预检
   *  认了它,结论才是带着这份调整发起会得到的那一个。令牌面不得携带(422) */
  participantOverrides?: ParticipantOverride[]
}

/** 单条预检结论 — 全部是「这条方案配置」的事实,不是用例状态(§1.4) */
export interface PrecheckResult {
  batchFacts?: import('./generated/openapi').SchemeBatchFacts | null
  resourceVersion?: string | null
  /** 这次预检实际读取的场景行版本(改造计划 S05):调用方 v2 发起时经
   *  expectedScenarioRevision 原样带回(初值 0 合法)。场景不可读的结论里为空;
   *  旧后端不带这个键 */
  scenarioRevision?: number | null
  /** v2 预检签发的本次输入凭据(改造计划 S05;HMAC 签名的 JSON,无状态:载荷
   *  只有版本与 id)。预检入参不带 execConfigContract 时不签发(null / 不带);
   *  v2 发起经 inputCredential 原样带回,服务端逐项复核 */
  inputCredential?: string | null
  scenarioId: string
  schemeId: string
  /** false = 场景不可读/不存在(不泄露存在性);此时其余字段无意义 */
  found: boolean
  /** 方案本体存在(被删 → 不可跑,去工作台重建) */
  schemeFound: boolean
  /** 「派发硬门会不会拒」(2026-12-16 第五份评审起):false = 发起会被 409
   *  —— 方案自身的问题(数据集被删 / 注入悬空 / 待修复)、地址未落点、
   *  标签混拼或不可解析、所选凭证池缺槽 / 歧义 / 缺登录口、生效配置或
   *  上下文不可用、预检没完成(checkError)。此前地址 / 标签 / 缺槽 /
   *  登录口只提示、这里仍为 true,「预检通过」的条发起被拒 */
  schemeValid: boolean
  /** 方案引用但已删的数据集 */
  deadDatasetIds: string[]
  /** dispatch 侧同口径判死的注入条目 id(执行时会被跳过) */
  danglingEntryIds: string[]
  /** steps 引用了、但三层地址链皆缺的 service —— 阻断(409 address_missing)。
   *  「查表失败」不在这里,单列 checkError */
  unboundServices: string[]
  /** authz W6:场景依赖属主内置凭证、而我名下没有同名别名的清单
   * (执行人 ≠ 属主时内置凭证当空 → 跑起来必在认证段失败);空 = 无告警 */
  builtinAuthShadowed?: string[]
  /** S8 收口:身份条目在我个人池未装载(派发 fail-fast 同源);空 = 齐备。
   *  按所选凭证池非空即阻断(2026-12-16 起) */
  missingAuths?: string[]
  /** 歧义单列 —— 同引用多候选无同标签唯一命中
   *  (执行将 409 account_ambiguous),不再混标「缺失」误导排障 */
  ambiguousAuths?: string[]
  /** 项目凭证池的缺槽清单(null = 不适用:非普通项目 / 非成员) */
  projectMissingAuths?: string[] | null
  /** 同上,项目池歧义单列(null = 不适用) */
  projectAmbiguousAuths?: string[] | null
  /** §8.5 语义改写:执行标签不可解析(条目标签 > 项目默认 > 平台默认
   *  均未命中)且场景用到身份条目 —— missingAuths 全数罗列只是表象;
   *  派发侧 409 env_unspecified。混拼不连坐(见 envMixed) */
  envUnspecified?: boolean
  /** §8.5:多身份标签不一致(混拼)—— 派发侧 409 env_mixed */
  envMixed?: boolean
  /** 冲突定位(P06 第一片):混拓名单的逐条坐标 —— envMixed=true 时非空。
   *  system/envName 为 null = 服务主档/环境表查无该行(条目另有 missing
   *  分类,不在这里连坐);界面显示回退 标签#envId */
  envConflicts?: {
    alias: string
    system: string | null
    envId: number
    envName: string | null
  }[]
  /** §8.5:本次标签快照 {environmentId, environmentSource}(链空 = null) */
  envContext?: { environmentId: number; environmentSource: string } | null
  /** §8.5:跨标签凭证提示(账户标签 ≠ 执行标签 —— 凭证解耦,不拦截) */
  envWarnings?: string[]
  /** 生效执行配置不可加载(码同派发面 404 exec_config_not_found):非空即
   *  该条不可跑(schemeValid=false),其余检查不进行。省略 execConfigId 与
   *  派发一样落到项目默认行,默认行失权同样在此报 */
  execConfigError?: { code: string; message?: string } | null
  /** Q04:这次生效的是哪一行(id;显式或项目默认行;null = 无配置)与由谁定
   *  —— scheme = 方案固定 / personal、project = 请求显式选的个人 / 项目
   *  配置 / project_default = 场景所属项目的默认行;null = 无配置。配置不可
   *  加载时两者皆空(原因在 execConfigError);参与者缺口 / 绑定失效是在配置
   *  解析之后才定论的,照常带上(修复入口靠它指到那一行的编辑器) */
  execConfigId?: number | null
  execConfigSource?: 'scheme' | 'personal' | 'project' | 'project_default' | null
  /** 生效上下文不可用(2026-12-15 第二轮评审 P1-03,码同派发面):临时绑定
   *  的别名失效(binding_alias_unknown / binding_alias_mismatch,带 service /
   *  alias)、方案绑定的账户组合已不存在(identity_combo_missing)、选了项目
   *  凭证而执行人用不了(credential_source_invalid)。非空即该条不可跑,
   *  其余检查不进行 —— 派发在同一处拒绝 */
  contextError?: {
    code: string
    message?: string
    service?: string
    alias?: string
    comboId?: number
    /** code = scheme_revision_conflict(第五份评审):调用方带的版本与库里
     *  的当前版本 */
    expectedRevision?: number
    currentRevision?: number
    /** code = scheme_revision_conflict(第六份评审):对不上的是实体 —— 方案被
     *  删除后在同一个编号上重建(两边的修订可能相同) */
    schemeRecreated?: boolean
    /** code = participant_label_conflict(映射来源第一步):同名的参与者标签 */
    labels?: string[]
    /** code = participant_binding_stale:失效的那几格(participants.stale_targets
     *  的形状:key / display / service / label / target / now) */
    bindings?: Array<{
      key: string; display: string; service: string; label: string
      target: string; now: string | null
    }>
    /** code = participant_override_invalid(第三步第三片):调整本身不合法的
     *  四种之一 —— undeclared 不是声明的「参与者 × 服务」/ duplicate 同一处
     *  调了两次 / unreferenced 没有步骤引用 / target 条目不存在或已属于别的
     *  基础服务;明细随带(key / service / participants / bindings) */
    reason?: 'undeclared' | 'duplicate' | 'unreferenced' | 'target'
    key?: string
    participants?: Array<{ key: string; display: string; service: string; label: string }>
  } | null
  /** 预检没完成(2026-12-16 第五份评审):{code, message},目前只有
   *  address_lookup_failed(部署地址查表失败)。非空即该条不可跑、其余检查
   *  不进行 —— 与「地址确实缺失」(unboundServices,阻断)分开:查表失败
   *  不是配置问题,不该引去改本来正常的部署;重新预检即可 */
  checkError?: { code: string; message?: string } | null
  /** 方案待修复(§20.3):schemeValid=false,去方案工作台走修复入口 */
  repairBlocked?: boolean
  repairReason?: string | null
  /** 换用后取用集不在执行配置圈定集里的条目(409 identity_not_circled) */
  notCircled?: string[]
  /** 登录口缺:账户可解,但所属「系统 × 标签」实例未配登录地址 —— 派发
   *  409 login_missing 的同一组;按所选凭证池判。阻断(2026-12-16 起) */
  loginMissing?: Array<{ alias: string; system: string; envId: number }>
  /** 参与者待匹配(映射来源第一步,2026-12-17):步骤引用了场景声明的参与者
   *  标签,而所选取的执行配置行里没有它的映射。非空即该条不可跑(schemeValid
   *  =false)、其余检查不进行 —— 派发在同一处 409 participant_unmapped;
   *  缺口标签不再报成「条目未登记」 */
  participantGaps?: ParticipantGap[]
  /** 请求级的临时调整里生效的那些(第三步第三片):与生效预览的参与者行、
   *  执行快照里的那一份同形。空 = 这次没有调整;调整不合法走 contextError */
  participantOverrides?: ParticipantOverrideRow[]
}

/** 生效的一条临时调整:请求里的那三项 + 场景里的显示名与标签 + 调整前
 *  执行配置里的原条目(null = 原来是缺口) */
export interface ParticipantOverrideRow extends ParticipantOverride {
  display: string
  label: string
  originalIdentity: string | null
}

/** 一个待匹配的参与者:键 / 显示名 / 声明的服务键 / 标签 */
export interface ParticipantGap {
  key: string
  display: string
  service: string
  label: string
  /** 这一格为什么没匹配上(第四步第一片):`override_orphaned` = 执行配置条目
   *  引用的参与者组合里已经没有这个参与者,配置里对它的覆盖还在(覆盖不顶上,
   *  按未匹配处理)。没有原因的缺口不带这个键;旧后端恒不带 */
  reason?: 'override_orphaned'
}

/** 批量预检:队列 N 条一次发回判定面(失效判定的服务端唯一实现,§1.6) */
export async function precheckRun(items: PrecheckItem[]): Promise<PrecheckResult[]> {
  const { data } = await http.post<PrecheckResult[]>('/run/precheck', items)
  return data
}

export async function listStrategyKinds(): Promise<StrategyKindView[]> {
  const { data } = await http.get<StrategyKindView[]>('/strategy-catalog')
  return data
}

export async function getStrategyKindFull(kind: string): Promise<StrategyKindDetailView> {
  const { data } = await http.get<StrategyKindDetailView>(`/strategy-catalog/${encodeURIComponent(kind)}/full`)
  return data
}

/** plate call 投影（4.8）—— binding 只读展示（method/path 模板/timeout）。
 *  M4/6.2：场景 call 不存 binding 派生字段，展示面由投影提供；
 *  结果不可变，消费方（useEndpointProjection）会话级缓存。 */
export interface CallProjectionView {
  protocol?: string
  method?: string
  path?: string
  timeout?: number
  headers?: Record<string, string>
  service?: string
}

export async function getEndpointProjection(
  endpointId: string, ref?: string,
): Promise<CallProjectionView> {
  const { data } = await http.get<{ item: CallProjectionView }>(
    `/endpoint-catalog/${encodeURIComponent(endpointId)}/projection`,
    { params: ref && ref !== 'working' ? { ref } : {} })
  return data.item ?? {}
}
