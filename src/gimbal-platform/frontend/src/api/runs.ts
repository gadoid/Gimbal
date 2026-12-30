/**
 * api/runs.ts —— 运行读面 client(S7.3 起:生效预览)。
 *
 * 契约对齐后端 app/routers/runs.py POST /runs/preview(S5 落地):
 * 本次执行将生效的 地址/条目装载/carry 逐值带来源,不含明文凭证;
 * 读闸同预检(不可读场景 404,不泄露存在性)。环境随身份标签链解析
 * (§8.2:身份 > 项目默认 > 平台默认),与执行同源。
 *
 * 第三步第三片(台账 §3.152;Q05)起另有两样:预览的参与者行带步骤、来源、
 * 原条目与实际账户(运行弹窗的参与者明细表据它画);请求可带
 * participantOverrides —— 请求级的临时调整,与发起、预检同一个字段。候选
 * 读面 GET /runs/participant-candidates:一个「参与者 × 服务」这一次能选
 * 哪些身份条目(JWT 专属)。
 */
import http from './http'

/** 请求级的临时调整(仅本次使用):场景声明的一个「参与者 × 服务」这一次
 *  用哪个身份条目。key / service 定位到标签 p-<键>-<服务>;identity = 登记
 *  的身份条目名。并进执行配置的参与者映射后走同一道门,随发起清除、不改
 *  执行配置。挂在哪一层由入口定:单场景(含令牌面)在请求顶层;编排图与场景集
 *  逐单元给(GraphUnitSpec / 场景集请求体按单元键的那一份,第五步 5-3);
 *  顶层与 graph 同发、临时调用携带 → 后端 409 */
export interface ParticipantOverride {
  key: string
  service: string
  identity: string
}

/** 候选读面的入参(与发起请求的同一份凭证来源:候选按这次执行的池取用);
 *  改造计划 S09 起另带与生效预览同一组配置选择 —— 两个配置键互斥,后端按
 *  「请求显式 > 方案固定 > 项目默认」取到这次生效的那一行,圈外的条目标
 *  not_circled;都不带 = 没有圈定可比(与此前逐字节相同) */
export interface ParticipantCandidatesParams {
  scenarioId: string
  key: string
  service: string
  credentialSource?: 'personal' | 'project'
  execConfigId?: number
  execConfigMode?: 'project_default'
  schemeId?: string
}

/** 候选里这一个条目不可选的原因:所选池里取不到 / 取用有歧义 / 在这次生效
 *  配置的圈定之外(决策 1「圈定即承诺」,与预检 / 派发的 identity_not_circled
 *  同一道门 —— 圈外优先于取用原因,账户照给) */
export type CandidateProblem = 'account_missing' | 'account_ambiguous' | 'not_circled'

export interface CandidateAccount {
  id: number
  username: string
  envId: number
  isDefault: boolean
}

export interface ParticipantCandidate {
  aliasName: string
  display: string | null
  envId: number
  baseService: string
  refMode: string
  /** 取到的账户(账号明文 —— 是执行人自己的池;不带口令与账号扩展字段) */
  account: CandidateAccount | null
  /** 取不到的原因;null = 可用 */
  problem: CandidateProblem | null
  /** 这个账户「系统 × 标签」的实例登录口;null = 没有实例行或没配(以
   *  登录态面引用这个条目的步骤派发时会 409 login_missing) */
  loginUrl: string | null
}

export interface ParticipantCandidates {
  key: string
  display: string
  service: string
  label: string
  /** 声明服务的基础服务(别名式的服务键折回基础服务) */
  baseService: string
  /** 基础服务所属的系统;null = 基础服务不在主档 */
  system: string | null
  credentialSource: 'personal' | 'project'
  candidates: ParticipantCandidate[]
  /** 这个系统下、所选池里的全部账户 —— 候选为空而它不为空,就是「账户
   *  登记好了、还没有身份条目指向它」 */
  poolAccounts: CandidateAccount[]
  /** 这次生效的配置行圈定的条目(空 = 未圈定 / 没带配置选择);旧后端不带 */
  circled?: string[]
  /** 这次生效的那一行与「由谁定」(personal / project / scheme / project_default);
   *  没带配置选择且没有项目默认 = null;旧后端不带 */
  execConfigId?: number | null
  execConfigSource?: string | null
}

/** 候选读面:读闸同生效预览(读不到 404);声明的「参与者 × 服务」不在
 *  场景里 404 participant_not_declared;选项目凭证而执行人不是成员 409
 *  credential_source_invalid;带了的配置行用不了 404 exec_config_not_found
 *  (不降级成「没有配置」)、方案不存在 404 run_scheme_not_found、两个配置键
 *  互斥 422 exec_config_invalid */
export async function getParticipantCandidates(
  params: ParticipantCandidatesParams,
): Promise<ParticipantCandidates> {
  return http.get<ParticipantCandidates>('/runs/participant-candidates', { params })
    .then((r) => r.data)
}

export interface PreviewRequest {
  scenarioId: string
  schemeId?: string
  /** 服务键 → {alias}(S6 后唯一形态;url/authAlias 后端 422) */
  serviceBindings?: Record<string, { alias: string }>
  /** authz M2a S8:凭证来源(同执行请求;'project' = 项目凭证池) */
  credentialSource?: 'personal' | 'project'
  /** 执行配置分层②:显式选定(缺省 = 默认链,默认配置占 env 位④/
   *  私有区 carry);与执行同链 */
  execConfigId?: number
  /** Q04:「跟随项目默认」压过方案固定(与发起请求 execConfigMode 同一个
   *  字段);与 execConfigId 同发 422 */
  execConfigMode?: 'project_default'
  /** 新版交互契约标记(改造计划 S05;台账 §3.196 契约里已有,§3.199 接上宿主):
   *  与发起请求 / 预检入参 / 取数参数同一个字段 —— 跟随项目默认时解析到的默认行
   *  按显式语义换用。由 utils/run-precheck 的 execChoiceToRequest 并入,宿主不手拼 */
  execConfigContract?: 'v2'
  /** 方案版本校验(2026-12-16 第五份评审,与发起请求同一个字段):带了就与
   *  库里的当前版本比,不一致 409 scheme_revision_conflict(待修复闸之后);
   *  缺省 = 不校验。与 expectedSchemeUid 成对(第六份评审:版本 = 实体 + 修订) */
  expectedRevision?: number
  expectedSchemeUid?: string
  /** 请求级的临时调整(第三步第三片,Q05):与发起、预检同一个字段、同一次
   *  解析;令牌面不得携带(422),不合法 409 participant_override_invalid */
  participantOverrides?: ParticipantOverride[]
}

/** 来源标签 → 中文(S7.3 生效预览展示;口径 = run_prepare.resolve_effective_config)。
 *  环境标签链(§8.2):身份 > 项目默认 > 平台默认;explicit/scheme/
 *  preference/exec_config* 只出现在历史快照回放面,原样透出仅作展示。 */
export const PREVIEW_SOURCE_LABELS: Record<string, string> = {
  authored: '场景声明',
  deployment: '服务注册',
  identity: '身份标签',
  project: '项目默认',
  default: '平台默认',
  explicit: '本次指定',
  scheme: '方案',
  preference: '我的偏好',
  exec_config: '执行配置',
  exec_config_default: '默认执行配置',
}

/** carry 来源形如 "{scope}:{scopeId}:base|alias|instance:{envId}"(scope
 * = project/user;scopeId 为公共项目 id 时即「全局层」);分层②的配置
 * 覆盖层另有 'exec_config' 一档;§8.9 实例档来源带环境坐标(系统×环境
 * 部署默认,压过服务档)。拆层名供展示。 */
export function carrySourceLabel(source: string): string {
  if (source === 'exec_config') return '执行配置覆盖'
  const m = /^(project|user):(\d+):(base|alias)$/.exec(source)
  if (m) {
    const scope = m[1] === 'project' ? '项目层' : '个人层'
    return m[3] === 'alias' ? `${scope}·别名` : scope
  }
  const mi = /^(project|user):(\d+):instance:(\d+)$/.exec(source)
  if (mi) {
    return `${mi[1] === 'project' ? '项目层' : '个人层'}·实例`
  }
  // 层默认值是两段式 `{scope}:{scopeId}`(后端
  // defaults_out 无档位后缀)—— 此前不匹配任何分支,来源列原样显示坐标串。
  const md = /^(project|user):(\d+)$/.exec(source)
  if (md) return md[1] === 'project' ? '项目层默认' : '个人层默认'
  return source
}

export interface PreviewEnv {
  environmentId: number | null
  environmentSource: string | null
}

export interface PreviewService {
  url: string
  source: string
  alias?: string
}

export interface PreviewAuth {
  bindingId: number
  system: string
  envId: number | null
  isDefault: boolean
  /** authz M2a S8:取用池('personal' | 'project') */
  source?: string
  /** 分层②:条目被执行配置绑定换用时标 'exec_config'(键 = 声明条目,
   *  取用行 = configuredSlot;缺省 = 别名声明槽) */
  slotSource?: string
  configuredSlot?: string
  /** 这一行实际取到的账户的账号(第三步第三片;不带口令与账号扩展字段) */
  username?: string
}

export interface PreviewCarryValue {
  value: unknown
  source: string
}

export interface EffectiveConfigPreview {
  env: PreviewEnv | null
  services: Record<string, PreviewService>
  auths: Record<string, PreviewAuth>
  missingAuths: string[]
  carry: Record<string, Record<string, PreviewCarryValue>>
  carryDefaults: Record<string, PreviewCarryValue>
  /** schemeId="raw"(零方案裸配方)专属:carry 关闭,不装配(派发同款);
   *  空的 carry / carryDefaults 不等于「未配置 carry」 */
  carrySkipped?: boolean
  /** Q04:这次生效的执行配置是哪一行(显式或项目默认行;null = 无配置)与
   *  由谁定(scheme / personal / project / project_default;无配置为 null) */
  execConfigId?: number | null
  execConfigSource?: 'scheme' | 'personal' | 'project' | 'project_default' | null
  /** 参与者(映射来源第一步,2026-12-17):步骤引用到的参与者标签逐个列出,
   *  identity = 解析到的身份条目,null = 缺口(只展示不抛;真拒在派发 409
   *  participant_unmapped)。没有参与者的场景不带这个键 */
  participants?: PreviewParticipant[]
}

/** 这一行实际取到的账户(取不到 = null:缺口,或所选池里没有它引用的账户) */
export interface PreviewParticipantAccount {
  id: number
  username: string
  envId: number
  isDefault: boolean
}

export interface PreviewParticipant {
  key: string
  display: string
  service: string
  label: string
  identity: string | null
  /** 被哪几步用到(序号从 1 起,与报错里的「第 N 步」同一个数) */
  steps?: number[]
  /** 前置 / 收尾条目里引用到的(setup / teardown,没有步骤序号) */
  hooks?: Array<'setup' | 'teardown'>
  /** 这一格的身份由谁定:exec_config = 生效执行配置行的映射;request_override
   *  = 本次请求的临时调整;缺口 null。旧后端不带这个键(undefined) */
  source?: 'exec_config' | 'request_override' | null
  /** 调整前执行配置里的原条目 —— 只有临时调整过的行带;null = 原来是缺口 */
  originalIdentity?: string | null
  /** 实际取到的账户;取不到为 null。旧后端不带这个键 */
  account?: PreviewParticipantAccount | null
  /** 缺口的原因(第四步第一片;与预检 participantGaps 同款):`override_orphaned`
   *  = 执行配置条目引用的参与者组合里已经没有这个参与者,配置里对它的覆盖
   *  还在。只有这一种原因的缺口行带;旧后端恒不带 */
  reason?: 'override_orphaned'
}

export function previewEffectiveConfig(
  body: PreviewRequest,
): Promise<EffectiveConfigPreview> {
  return http.post<EffectiveConfigPreview>('/runs/preview', body)
    .then((r) => r.data)
}
