/** integration.ts — 外部系统集成 P1(功能/模板 + 批量卡片 + 平台凭证)。 */
import http from '@/api/http'

export interface IntegrationInstance {
  state: 'idle' | 'running' | 'paused' | 'none' | 'removed'
  enabled: boolean
  lastRunAt: string | null
  lastError: string
  pausedReason: string
  nextRunAt: string | null
  failStreak: number
  /** 集成线 v2(I2 双出过渡):运行状态 × 检查结论分立 */
  runStatus: string
  checkStatus: string
  checkMessage: string
  checkChangedAt: string | null
  /** W0b④:缺失别名全集(与执行期暂停判定同口径 = 任一缺失即列) */
  missingCredentials?: string[]
  /** authz M2a S8:实例凭证来源('project' = 项目凭证;personal = 持有人) */
  credentialSource?: string
}

/** 集成模板的位名(与后端登记逐一对应,授权体系切片 2b ⑤;适配在
 *  utils/rowCaps.ts 与 utils/rowActions.ts)。四个订阅面的位(run / pause /
 *  unsubscribe / resume)说的是「我的那份订阅」;fork / platformize / transfer
 *  只对公共模板成立,edit 是模板管理 —— 入口在行上的 ⋯ 菜单(公共库行另把
 *  「复制…」外显),与详情页头同一份登记。 */
export const INTEGRATION_TASK_BITS = [
  'edit', 'unbind', 'delete', 'run', 'subscribe', 'fork', 'platformize',
  'transfer', 'pause', 'unsubscribe', 'resume',
] as const
export type IntegrationTaskCapabilities = Record<
  (typeof INTEGRATION_TASK_BITS)[number], boolean>

export interface IntegrationTaskItem {
  id: number
  name: string
  ownerId: number
  mine: boolean
  /** 行能力位(授权体系切片 2b ⑤起下发):前端据此显隐行内动作,不按
   *  属主 / 订阅状态自推。管理权的旧投影 canManage 随切片 2c ⑥ 在前后端
   *  一并退役(详情 / 列表 / 卡片三个面都不再下发)。 */
  capabilities?: IntegrationTaskCapabilities
  visibility: string
  /** S7.0:所属项目 id(public = 公共项目 / 普通项目;null = 私有) */
  projectId?: number | null
  targetType: string
  scenarioId: string | null
  suiteId: number | null
  schemeId: string | null
  targetSystem: string
  triggerCron: string
  cronText: string
  resultPolicy: string
  cardTemplate: string
  removed: boolean
  instance: IntegrationInstance | null
  /** W0b④:消费面字段(创建/列表/订阅回显) */
  authAliases?: string[]
  subscribed?: boolean
  /** webhook v4:注册令牌(管理者视角;公共模板对非属主隐藏) */
  tokenId?: number | null
  tokenName?: string | null
  tokenKind?: string | null
  clientRef?: string | null
  /** authz M2a S8:普通项目模板可选凭证来源(项目 / 个人) */
  projectCredentialsAvailable?: boolean
}

export interface FunctionCardData {
  id: string
  name?: string
  state?: string
  enabled?: boolean
  lastRunAt?: string | null
  lastError?: string
  cronText?: string
  stale?: boolean
  /** Y4:卡片输出投影(output_mapping 投影/空 mapping = 全量;已脱敏) */
  outputs?: Record<string, unknown>
  /** Y4:模板(status|kv|counter|list;缺省 status) */
  cardTemplate?: string
  /** 集成线 v2(I2):run/check 分立出参 */
  runStatus?: string
  checkStatus?: string
  checkMessage?: string
  checkChangedAt?: string | null
  /** 暂停原因(§3.3 全集):auth_failed/missing_credential/
   * template_changed/made_private/manual/fail_streak/scope_denied/
   * token_revoked/token_invalidated/token_expired/
   * token_owner_ineligible/resource_not_allowed —— 令牌类暂停各有
   * 专属恢复路径(续期/重新生成自动恢复;吊销先解绑)。 */
  pausedReason?: string
  /** W4:连续失败计数(fail_streak 暂停门面显示「N 次」) */
  failStreak?: number
  /** W0b④/W3:缺失别名全集(角标跳转「我的凭证」定位用) */
  missingCredentials?: string[]
}

/** ── 集成线 v2(I3,方案 §2.5):run/check 人话映射(卡片与集成中心共用)── */

/** 运行状态角标文案;ok = 无角标(主结论直接呈现) */
export const RUN_BADGE_TEXT: Record<string, string> = {
  ok: '运行正常',
  auth: '凭证失效',
  timeout: '超时',
  transport: '网络异常',
  contract: '契约不符',
  channel: '通道故障',
}

/** 检查结论文案(主状态灯:pass 绿 / fail 红 / none 无灯 / unknown 灰) */
export const CHECK_TEXT: Record<string, string> = {
  pass: '检查通过',
  fail: '检查不通过',
  none: '无断言',
  unknown: '结论未知',
}

/** run ≠ ok 即运行异常(主结论置灰 + 角标 + lastError 摘要) */
export function runAbnormalOf(runStatus?: string | null): boolean {
  return !!runStatus && runStatus !== 'ok'
}

/** 暂停原因 → 展示文案(单源,工作台功能卡角标与集成中心状态列共用;
 *  C1 平台模式退役后 scope_denied 统一「场景非公共」口径)。双上下文
 *  字段:list = 集成中心「运行状态」列(长口径),badge = 功能卡角标
 *  (短口径)。fail_streak 由调用方插值次数不入表;查表缺省兜底
 *  「已暂停」同样留在调用方 —— 所以后端每发射一个新原因,这里就必须有
 *  一条,否则用户只看得到「已暂停」、不知道为什么。与后端发射集的对账见
 *  __tests__/pausedReasonVocab.test.ts。 */
export const PAUSED_REASON_TEXT: Record<string, { list: string; badge: string }> = {
  auth_failed: { list: '凭证失效', badge: '凭证失效' },
  missing_credential: { list: '缺凭证', badge: '缺凭证' },
  template_changed: { list: '内容已变更·待确认', badge: '内容已变更' },
  made_private: { list: '已转私有·待确认', badge: '已转私有' },
  token_revoked: { list: '令牌已吊销·待解绑', badge: '令牌已吊销' },
  token_invalidated: { list: '令牌已失效·待重新生成', badge: '令牌已失效' },
  token_expired: { list: '令牌已到期·待续期', badge: '令牌已到期' },
  token_owner_ineligible: { list: '令牌属主角色不足', badge: '令牌属主不足' },
  resource_not_allowed: { list: '超出令牌范围', badge: '超出令牌范围' },
  scope_denied: { list: '场景非公共', badge: '场景非公共' },
  inbound_disabled: { list: '入站已关闭', badge: '入站已关闭' },
  manual: { list: '已暂停(本人)', badge: '已暂停' },
  // H3(清理):账号停用期间暂停;重新启用后不自动复活,本人「启动」恢复
  holder_inactive: { list: '账号停用期间已暂停·待启动', badge: '账号停用' },
  // 清理(词表补齐):以下五型后端早已发射,此前查表落空。前两型是同意闸
  // 的另外两种(与 template_changed / made_private 同族):方案待修复后要
  // 重新确认,公共模板要复制到普通项目再订阅 —— 落空时这句指路整段丢失
  scheme_blocked: { list: '运行方案待修复·待确认', badge: '方案待修复' },
  public_template: { list: '公共模板需复制到普通项目后订阅', badge: '公共模板' },
  precheck_config: { list: '配置预检未过·待修复', badge: '配置待修复' },
  dispatch_unknown: { list: '派发结果不明·待人工处置', badge: '结果不明' },
  token_holder_invalid: { list: '令牌负责人失格·待换绑', badge: '负责人失格' },
}

/** 跨项目聚合面(切片 12 保留清单):我的私有 + 公共项目 + 我所在项目
 *  (令牌主体只回本令牌注册的模板)。项目镜头走
 *  :func:`listProjectIntegrationTasks`(路径 = 唯一归属;再带
 *  ``?projectId=`` 后端 422 指路)。 */
export async function listIntegrationTasks(): Promise<IntegrationTaskItem[]> {
  const { data } = await http.get<{ items: IntegrationTaskItem[] }>(
    '/integration/tasks')
  return data.items
}

/** 项目镜头列表(切片 7 薄路由):可见性 = 项目可见。 */
export async function listProjectIntegrationTasks(
  projectId: number,
): Promise<IntegrationTaskItem[]> {
  const { data } = await http.get<{ items: IntegrationTaskItem[] }>(
    `/projects/${projectId}/integration-tasks`)
  return data.items
}

/** 项目内模板详情(切片 12:全局 GET /integration/tasks/{id} 退役;
 *  行须属于路径项目否则 404 not_found)。出参与列表行同构
 *  (_tpl_out_full),含 instance/authAliases/missingCredentials/
 *  tokenId/tokenName。 */
export async function getProjectIntegrationTask(
  projectId: number, id: number | string,
): Promise<IntegrationTaskItem> {
  const { data } = await http.get<IntegrationTaskItem>(
    `/projects/${projectId}/integration-tasks/${id}`)
  return data
}

/** 个人区缺省归属创建(切片 12 收敛后的保留面):私有模板 + 场景在
 *  本人默认私有空间(§11.5 同区闸);``projectId``/``visibility=public``
 *  交互主体已退役 → 后端 422 指路项目路径。 */
export async function createIntegrationTask(body: {
  name: string
  scenarioId: string
  schemeId?: string | null
  triggerCron?: string
  resultPolicy?: string
  targetSystem?: string
}): Promise<IntegrationTaskItem> {
  const { data } = await http.post<IntegrationTaskItem>(
    '/integration/tasks', { ...body, visibility: 'private' })
  return data
}

/** 项目内创建(切片 12:归属 = 路径项目;公共路径 visibility 须为
 *  public,普通/私有路径禁止 public —— 后端裁,前端按项目 kind 传)。 */
export async function createProjectIntegrationTask(
  projectId: number, body: {
    name: string
    scenarioId: string
    schemeId?: string | null
    triggerCron?: string
    resultPolicy?: string
    visibility: 'private' | 'public'
    targetSystem?: string
  },
): Promise<IntegrationTaskItem> {
  const { data } = await http.post<IntegrationTaskItem>(
    `/projects/${projectId}/integration-tasks`, body)
  return data
}

export async function patchIntegrationTask(
  id: number, body: Record<string, unknown>,
): Promise<IntegrationTaskItem> {
  const { data } = await http.patch<IntegrationTaskItem>(
    `/integration/tasks/${id}`, body)
  return data
}

export async function deleteIntegrationTask(id: number): Promise<void> {
  await http.delete(`/integration/tasks/${id}`)
}

/** 公共模板复制(D8,1C):目标项目缺省 = 本人默认私有空间,显式 = 有创建权的
 *  项目(公共项目 422);name 缺省沿用源模板名。副本 = 模板 + 它引用的场景
 *  (含数据集与方案)+ 首份订阅,归复制者所有。 */
export async function forkIntegrationTask(
  id: number, body: { projectId?: number | null; name?: string | null } = {},
): Promise<IntegrationTaskItem> {
  const { data } = await http.post<IntegrationTaskItem>(
    `/integration/tasks/${id}/fork`, body)
  return data
}

/** 转移维护者(仅公共模板;现任维护者或平台 admin 可做)。连带:解绑注册令牌
 *  (回调停发)、删除原维护者自己的实例;其他订阅不动。受让人资格由端点读
 *  表 D 判(422 transferee_invalid 带文案)。 */
export async function transferIntegrationTask(
  id: number, toUserId: number,
): Promise<{ transferredTo: number; taskId: number }> {
  const { data } = await http.post(`/integration/tasks/${id}/transfer`, { toUserId })
  return data
}

/** UPC 3B:立即执行改走队列(202),受理即返回 executionId,
 * 不再同步等待运行结果 —— 调用方跳转执行详情查看进度与结论。 */
export async function runIntegrationTask(id: number): Promise<{
  executionId: number
  subscription: IntegrationInstance
}> {
  const { data } = await http.post(`/integration/tasks/${id}/run`)
  return data
}

export async function fetchFunctionCards(
  ids: string[],
): Promise<FunctionCardData[]> {
  const { data } = await http.post<{ items: FunctionCardData[] }>(
    '/integration/cards', { ids })
  return data.items
}

// ── W1(个人侧方案 §2):创建前置预览 ────────────────────────────
export interface ScenarioPreview {
  /** 场景+方案所需身份条目(${auth.*} 扫描 ∪ 步骤服务条目;S6) */
  authAliases: string[]
  /** 当前用户「我的凭证」中缺失的别名(任一缺失即列) */
  missingCredentials: string[]
  /** 场景声明 working(预览执行)—— 集成任务会拒绝触发 */
  workingPreview: boolean
}

export async function fetchScenarioPreview(
  scenarioId: string, schemeId?: string | null,
): Promise<ScenarioPreview> {
  const { data } = await http.get<ScenarioPreview>(
    '/integration/scenario-preview',
    { params: { scenarioId, ...(schemeId ? { schemeId } : {}) } })
  return data
}

// ── 平台凭证(admin)────────────────────────────────────────────

// ── W2(个人侧方案 §2):订阅 / 自管 ─────────────────────────────

/** 七项确认输入(D7,0071):cron、resultPolicy、targetSystem、
 * outputMapping、stateMapping、credentialSource 与 Scheme 选择;
 * schemeId 只用于请求寻址 —— 服务端在确认时解析出方案行并固化
 * 不可变 schemeUid(default 必须解析到唯一合法默认,raw 无 UID)。 */
export interface SubscriptionConfirmation {
  triggerCron: string
  resultPolicy: string
  targetSystem: string
  outputMapping: Record<string, unknown>
  stateMapping: Record<string, unknown>
  credentialSource: 'personal' | 'project' | null
  schemeChoice: 'default' | 'explicit' | 'raw'
  schemeId: string | null
  /** 0072(计划切片 2):执行配置绑定 —— 是绑定选择(不是七项确认
   *  输入);null = 未显式,派发按模板项目默认解析。改选后须带 DTO
   *  走 preview 重取摘要(指纹含配置投影 + revision)。 */
  execConfigId?: number | null
}

/** 0072:摘要面回显的绑定解析结果(未显式且无项目默认 = null) */
export interface SubscriptionExecConfigRef {
  id: number
  name: string
  revision: number
}

/** 0072:可绑定配置选项(本人个人行 + 模板项目行) */
export interface SubscriptionExecConfigOption {
  id: number
  name: string
  scope: 'user' | 'project'
  isDefault: boolean
  revision: number
}

export interface SubscriptionSummary {
  fingerprint: string
  /** 规范化确认回显(DTO 形态,可原样回传;编辑后带 DTO 走
   * previewIntegrationTask 重取摘要) */
  confirmation: SubscriptionConfirmation
  schemeUid: string | null
  steps: {
    service: string
    method: string
    path: string
    endpoint: string | null
    readonly: boolean
  }[]
  authAliases: string[]
  baseUrls: Record<string, string>
  datasetName: string | null
  cron: string
  /** 0072:本次解析到的执行配置(显式绑定或项目默认;null = 无配置层)
   *  与可绑定清单(对话框选择用) */
  execConfig?: SubscriptionExecConfigRef | null
  execConfigOptions?: SubscriptionExecConfigOption[]
  /** 绑定的执行配置换用跨环境(集成订阅暂不支持):不支持的原因;有值
   *  就不能确认(确认提交 409 exec_config_cross_env)。null = 没有跨环境
   *  换用 */
  crossEnvSwap?: string | null
}

export async function fetchSubscriptionSummary(
  id: number,
): Promise<SubscriptionSummary> {
  const { data } = await http.get<SubscriptionSummary>(
    `/integration/tasks/${id}/subscription-summary`)
  return data
}

/** 页面稿 P14(迁移 0085):比对结论 —— 一致 / 变了 / 未记录(0085 之前
 *  确认的旧订阅,下次确认才落分块记录)/ 算不出(当前条件装载失败) */
export type ConsentBlockState = 'same' | 'changed' | 'unrecorded' | 'unresolved'

/** 一个组块某一侧的可读值:身份类组块是对象,触发周期是字符串;只记摘要的
 *  三块(数据集首行 / 默认凭证命中 / 行级绑定)与没有的那一侧是 null */
export type ConsentReadValue = Record<string, unknown> | string | null

export interface ConsentCompareBlock {
  key: string
  /** 组块的人读名(后端给,前端不另抄一份) */
  label: string
  state: ConsentBlockState
  confirmed: ConsentReadValue
  current: ConsentReadValue
}

/** 「已确认版本 vs 当前有效条件 vs 最近执行」(GET subscription/compare)。
 *  看的是本人在该模板上的订阅;``subscribed`` 假 = 没有订阅,其余空。 */
export interface SubscriptionCompare {
  subscribed: boolean
  /** 订阅行上有分块记录(0085 之后确认过);false = 旧订阅 */
  recorded: boolean
  /** 当前指纹与订阅行上的一致(与派发前同意闸同一个判定) */
  matches: boolean
  /** null = 没有订阅;resolvable 假 = 当前条件算不出来,reason 说原因 */
  current: { resolvable: boolean; fingerprint: string | null; reason: string | null } | null
  consentedAt: string | null
  /** 负责人一行:当前持有人 + 项目令牌换绑前的持有人与时刻(没有换绑过 = null) */
  holder: {
    id: number
    name: string | null
    prevId: number | null
    prevName: string | null
    movedAt: string | null
  } | null
  /** 本订阅最近一条执行(派发时冻结的模板 / 配置版本);没有执行过 = null */
  latestExecution: {
    id: number
    status: string
    startedAt: string | null
    finishedAt: string | null
    templateRevision: number | null
    execConfigId: number | null
    execConfigRevision: number | null
  } | null
  blocks: ConsentCompareBlock[]
}

export async function fetchSubscriptionCompare(
  id: number,
): Promise<SubscriptionCompare> {
  const { data } = await http.get<SubscriptionCompare>(
    `/integration/tasks/${id}/subscription/compare`)
  return data
}

/** 0071:编辑后带 DTO 重取摘要(POST preview)—— 摘要、确认与派发
 * 指纹同一实现;提交时回带该次 fingerprint。 */
export async function previewSubscriptionConfirmation(
  id: number,
  confirmation: SubscriptionConfirmation,
): Promise<SubscriptionSummary> {
  const { data } = await http.post<SubscriptionSummary>(
    `/integration/tasks/${id}/subscription/preview`, confirmation)
  return data
}

export async function subscribeIntegrationTask(
  id: number,
  /** 0071:单次提交确认 DTO 与 expectedFingerprint —— 服务端按 DTO
   * 重算,失配 409 consent_stale(摘要之后内容又变,不得沿用旧摘要
   * 确认;并发修改同律)。 */
  confirmation: SubscriptionConfirmation,
  expectedFingerprint: string,
): Promise<IntegrationTaskItem> {
  const { data } = await http.post<IntegrationTaskItem>(
    `/integration/tasks/${id}/subscribe`,
    { confirmation, expectedFingerprint })
  return data
}

export async function unsubscribeIntegrationTask(id: number): Promise<void> {
  await http.delete(`/integration/tasks/${id}/subscription`)
}

export async function pauseMySubscription(
  id: number,
): Promise<IntegrationTaskItem> {
  const { data } = await http.post<IntegrationTaskItem>(
    `/integration/tasks/${id}/subscription/pause`)
  return data
}

export async function resumeMySubscription(
  id: number,
): Promise<IntegrationTaskItem> {
  const { data } = await http.post<IntegrationTaskItem>(
    `/integration/tasks/${id}/subscription/resume`)
  return data
}

/** 409/422 detail 提取(集成路由统一 {code, message} 信封)。 */
export function integrationErr(e: unknown): string {
  const resp = (e as { response?: { data?: unknown } })?.response
  const det = resp?.data as { detail?: { message?: string } | string } | undefined
  if (typeof det?.detail === 'string') return det.detail
  return det?.detail?.message || (e as Error).message
}

/** detail.code 提取(P2.2 订阅 409 consent_stale 分支处理用)。 */
export function integrationErrCode(e: unknown): string | undefined {
  const resp = (e as { response?: { data?: unknown } })?.response
  const det = resp?.data as { detail?: { code?: string } | string } | undefined
  return typeof det?.detail === 'object' ? det.detail?.code : undefined
}
