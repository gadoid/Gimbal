// 由 scripts/gen_frontend_contract.py 从 backend/contract/openapi.json
// 生成 —— 勿手改;单源事实在后端契约快照(gen_api_contract.py)。
// 切换策略:api/*.ts facade re-export,组件 import 面零改动。

// 账户组合的行能力位(授权体系切片 2b,登记在 ``authz/row_rules`` 的
// ``account_combo``):与改 / 删 / 设默认三个端点的门同一次登记。被方案引用
// 的组合删不掉是资源态,不进位 —— 位仍为真,端点回 409
// ``account_combo_in_use``。被**配置**引用的组合改 / 换默认归项目管理员
// (改造计划 S09 评审项):非管理员的 ``edit`` 位为假,端点回 403。
export interface AccountComboCapabilities {
  delete: boolean
  edit: boolean
  setDefault: boolean
}

// 引用这份(参与者)组合的执行配置:哪一套、它的哪些服务条目。
export interface AccountComboConfigRef {
  configId: number
  configName: unknown
  services: Array<unknown>
}

export interface AccountComboCreate {
  description?: unknown
  entries?: Array<ComboEntry>
  isDefault?: boolean
  kind?: unknown
  name: unknown
}

export interface AccountComboSchemeRef {
  comboId: number
  scenarioId: unknown
  scenarioName: unknown
  schemeId: unknown
  schemeName: unknown
}

// 整体替换式 PATCH。None = 不改;entries 显式给值(含 [])则整体
// 替换 —— 替换后逐条过保存面校验,条目有实质变化 revision +1。代次
// (``kind``)创建时定下,不可改:条目按行自己的代次校验。
export interface AccountComboUpdate {
  description?: unknown | null
  entries?: Array<ComboEntry> | null
  name?: unknown | null
}

export interface AccountComboView {
  capabilities?: AccountComboCapabilities | null
  configReferenceCount?: number
  configs?: Array<AccountComboConfigRef>
  description?: unknown
  entries: Array<ComboEntry>
  id: number
  isDefault: boolean
  kind?: unknown
  name: unknown
  projectId: number
  referenceCount?: number
  revision: number
  schemes?: Array<AccountComboSchemeRef>
  system?: unknown | null
}

export interface ActivityEvent {
  action?: unknown | null
  at: unknown
  batchId?: unknown | null
  clientRef?: unknown | null
  detail?: Record<string, unknown> | null
  endpointId?: unknown | null
  executionId?: number | null
  fromVersion?: unknown | null
  kind: "execution" | "scenario" | "adaptation" | "suite" | "integration" | "inbound"
  module?: unknown | null
  name?: unknown | null
  opCount?: number | null
  scenarioId?: unknown | null
  scenarioName?: unknown | null
  status?: unknown | null
  suiteId?: number | null
  taskId?: number | null
  toVersion?: unknown | null
  tokenId?: number | null
  tokenName?: unknown | null
}

export interface ActivityOut {
  events?: Array<ActivityEvent>
  sources?: Record<string, boolean>
}

export interface AliasCreate {
  aliasName: unknown
  baseService?: unknown | null
  display?: unknown
  envId?: number | null
  kind?: "plate" | "external"
  refUsername?: unknown
  ref_mode?: "default" | "username"
}

// M4 Page 信封(§6.3)。
export interface AliasListOut {
  items: Array<AliasOut>
  page?: number
  pageSize?: number
  total?: number
}

export interface AliasOut {
  aliasName: unknown
  baseService: unknown
  createdAt?: unknown | null
  display?: unknown
  envId?: number | null
  kind?: unknown
  refMode?: unknown
  refUsername?: unknown | null
  scenarioRefCount?: number | null
  slot?: unknown | null
  updatedAt?: unknown | null
}

export interface AliasPatch {
  baseService?: unknown | null
  display?: unknown | null
  kind?: "plate" | "external" | null
  refMode?: "default" | "username" | null
  refUsername?: unknown | null
}

// P02 批量换绑(v0.43 定稿):发起账户(同系统,``fromUsername``)的
// 一批「指定用户名引用」条目整批改指 ``toUsername`` —— 事务整批成功
// 或失败;跟随默认的条目不参与,不在 aliases 里。「原绑定未变」的旧值
// 只有 fromUsername 一个(不另收逐条期望值 —— 那与它语义重复)。
export interface AliasRebindIn {
  aliases: Array<unknown>
  fromUsername: unknown
  system: unknown
  toAccountId: number
  toProjectId?: number | null
  toSource: "personal" | "project"
  toUsername: unknown
}

export interface AnalyzeIn {
  kind: "scenario" | "suite"
  sourceId: unknown
}

export interface AnnouncementIn {
  body?: unknown
  hours?: number
  title: unknown
}

export interface AuditLogOut {
  action: unknown
  actorId?: number | null
  actorName?: unknown
  createdAt: unknown
  detail?: Record<string, unknown>
  id: number
  resourceId?: unknown | null
  resourceType?: unknown | null
}

// M4 Page 信封(§6.3)+ 可过滤动作词表 + 授权变更类动作(看板的流水
// 按「授权变更」筛时,前端据此给 chip;授权体系第 3 期)。
export interface AuditLogPage {
  actions?: Array<unknown>
  authzActions?: Array<unknown>
  items: Array<AuditLogOut>
  page?: number
  pageSize?: number
  total?: number
}

// 账户登记:system/env 必填(登录打到具体环境实例);登录口不收
// (在实例上)。
export interface AuthAccountCreateIn {
  accountFields?: Record<string, unknown>
  envId: number
  expires_in?: number
  isDefault?: boolean
  password: unknown
  system: unknown
  token_type?: unknown
  username: unknown
}

// 账户行的对外视图(password 恒掩码;解密注入由服务端完成)。
export interface AuthAccountOut {
  accountFields?: Record<string, unknown>
  created_at: unknown
  envId: number
  expires_in?: number
  id: number
  identityRefCount?: number
  isDefault?: boolean
  loginUrl?: unknown
  password_masked?: unknown
  scenarioRefCount?: number
  source?: "personal" | "project"
  system: unknown
  token_type?: unknown
  updated_at: unknown
  username: unknown
}

// username 不可改(账户实体键;换账号 = 删旧建新);system/env 改动
// 即换实体坐标(整账户迁移到另一系统/环境)。
export interface AuthAccountPatchIn {
  accountFields?: Record<string, unknown> | null
  envId?: number | null
  expires_in?: number | null
  isDefault?: boolean | null
  password?: unknown | null
  system?: unknown | null
  token_type?: unknown | null
}

// include_secrets=true 时的详情视图 — 附解密后的明文 password。
// 
// 仅限内网测试环境的策略放宽(2026-08-25 认证改造设计):场景配置页
// "从凭证池导入"需要把明文快照拷进 config.users(导出在前端本地拼装,
// 明文必须过客户端)。列表接口行为不变,不带密。
export interface AuthAccountSecretsOut {
  accountFields?: Record<string, unknown>
  created_at: unknown
  envId: number
  expires_in?: number
  id: number
  identityRefCount?: number
  isDefault?: boolean
  loginUrl?: unknown
  password: unknown
  password_masked?: unknown
  scenarioRefCount?: number
  source?: "personal" | "project"
  system: unknown
  token_type?: unknown
  updated_at: unknown
  username: unknown
}

// 调用身份草稿(保存期通道;架构一致性收窄)。
// 
// 只建 **username-ref 身份条目**,不创建账户、不碰密码 —— 凭证是
// 独立资产,由 ``POST /auths`` 即时写入本人池/项目池;身份是全局
// 声明,Admin 走 ``POST /service-aliases``,非 Admin 随场景保存
// 同事务建 username-ref 条目(本通道)。
export interface AuthDraftIn {
  baseService: unknown
  display?: unknown
  envId: number
  name: unknown
  username: unknown
}

// M4 Page 信封 + 全量类型计数(metaText 的服务端供给)。
export interface AuthListOut {
  items: Array<AuthAccountOut>
  page?: number
  pageSize?: number
  tokenTypeCounts?: Record<string, number>
  total?: number
}

// GET /auths/{id}/references(账户引用反查):ref 条目清单 + 场景
// 引用(经条目名聚合,实时扫,不建反向索引)。
export interface AuthReferencesOut {
  identityRefs?: Array<IdentityRefItem>
  scenarioRefs?: ScenarioRefsOut
}

// 角色能力参照:平台三角色 × 能力面、表 C 与各容器的主体矩阵、行能力
// 参照(全对象类型 × 七种主体形态)、三类项目 × 能力开关与行级功能开关。
// ``vocabulary`` 是合取项缩写的人话。
export interface AuthzReferenceOut {
  behaviors: RefBehaviors
  platform: RefPlatform
  rowCapabilities: RefRowCapabilities
  switches: RefSwitches
  vocabulary: Record<string, unknown>
}

export interface BatchDetail {
  batchId: unknown
  carryScope?: unknown | null
  carryScopeId?: number | null
  closedAt?: unknown | null
  createdAt: unknown
  endpointId: unknown
  endpointMethod?: unknown
  endpointName?: unknown
  endpointPath?: unknown
  fromVersion: unknown
  opCounts?: Record<string, number>
  operatorId: number
  ops?: Array<OpOut>
  snapshots?: Array<SnapshotRef>
  status: unknown
  toVersion: unknown
}

// M4 Page 信封(§6.3)。
export interface BatchListOut {
  items: Array<BatchOut>
  page?: number
  pageSize?: number
  total?: number
}

export interface BatchOut {
  batchId: unknown
  carryScope?: unknown | null
  carryScopeId?: number | null
  closedAt?: unknown | null
  createdAt: unknown
  endpointId: unknown
  endpointMethod?: unknown
  endpointName?: unknown
  endpointPath?: unknown
  fromVersion: unknown
  opCounts?: Record<string, number>
  operatorId: number
  status: unknown
  toVersion: unknown
}

// 批量提交入参（§5.3 直接切换/字段级的多场景聚合）。
export interface BatchSubmitIn {
  reviewConfirmed?: boolean
  scenarioIds: Array<unknown>
  system?: unknown | null
  targetRevision: unknown
}

// S4 列表行级层标签(flat bindings 之外的可见层明细)。
// ``serviceName`` = config_key(键域三级:条目/服务/系统,字段名沿
// 旧兼容);环境覆盖维已退役(§8.4,2026-11-17)。计划切片 5:墓碑行
// removed=true(值 SQL NULL;value 字段恒 None)。
export interface BindingRowOut {
  fieldPath: unknown
  removed?: boolean
  scope: unknown
  scopeId: number
  serviceName: unknown
  value?: unknown | null
}

export interface BindingsOut {
  bindings?: Record<string, Record<string, CarryEntryValueOut | CarryEntryRemovedOut>>
  rows?: Array<BindingRowOut>
}

export interface BoardEdge {
  from: unknown
  kind: "contains" | "refs" | "affects" | "ran" | "annotates"
  to: unknown
}

export interface BoardNode {
  id: unknown
  kind: "endpoint" | "table" | "topology" | "reference" | "scenario" | "execution" | "adaptation" | "card"
  label: unknown
  meta?: Record<string, unknown>
  quadrant?: "requirement" | "data" | "test" | "topology" | null
}

export interface BoardResponse {
  edges?: Array<BoardEdge>
  nodes?: Array<BoardNode>
  quadrants?: Record<string, unknown>
  subject: BoardSubject
  trails?: Array<BoardTrail>
}

export interface BoardSubject {
  degraded?: boolean
  fieldCount?: number
  id: unknown
  method?: unknown
  name?: unknown
  path?: unknown
  version?: unknown
}

export interface BoardTrail {
  kind: unknown
  path: Array<unknown>
}

export type Bracket = "before" | "after" | "main"

export interface CallbackIn {
  url?: unknown | null
}

export interface CardCreate {
  annotatesNodeId?: unknown | null
  body: unknown
  quadrant: "requirement" | "data" | "test" | "topology"
  subjectId: unknown
}

export interface CardOut {
  annotatesNodeId?: unknown | null
  authorId: number
  body: unknown
  createdAt?: unknown | null
  id: number
  isRoot?: boolean
  quadrant: "requirement" | "data" | "test" | "topology"
  subjectId: unknown
  subjectKind: unknown
  updatedAt?: unknown | null
}

export interface CardPatch {
  annotatesNodeId?: unknown | null
  body?: unknown | null
  quadrant?: "requirement" | "data" | "test" | "topology" | null
}

export interface CardsIn {
  ids: Array<unknown>
}

// POST /adaptations/carry-batches 请求体(spec §7):service 缺省 = 全局默认表。
// 
// S7.6:scope/projectId = 值表作用域(缺省 = 公共项目层;project 层
// 需 projectId;分权与 carry 写面同口径)。
export interface CarryBatchIn {
  projectId?: number | null
  scope?: unknown | null
  service?: unknown | null
}

// face 行的贡献端点上下文(G6):字段属于服务内哪个接口。
export interface CarryEndpointMini {
  id: unknown
  method?: unknown
  name?: unknown
  path?: unknown
}

export interface CarryEntryRemovedOut {
  removed: boolean
}

export interface CarryEntryValueOut {
  removed?: boolean
  value: unknown
}

export interface CarryFieldFace {
  description?: unknown
  endpoints?: Array<CarryEndpointMini>
  path: unknown
  type?: unknown
}

export interface CarryMapIn {
  bindings?: Record<string, _CarryEntryValue | _CarryEntryRemoved>
}

export interface CatalogEndpointRef {
  id: unknown
  service: unknown
}

export interface CatalogServiceRow {
  endpointCount: number
  kind?: unknown
  name: unknown
  system: unknown
}

export interface CatalogServicesOut {
  endpoints: Array<CatalogEndpointRef>
  plateReachable?: boolean
  services: Array<CatalogServiceRow>
}

export interface ChangePasswordIn {
  invalidateTokens?: boolean
  logoutOthers?: boolean
  new_password: unknown
  old_password: unknown
}

// 不可跑的一条原因:码 = 派发面会拒的那个码,话与预检行同一句。
export interface CheckCallBlocking {
  code: unknown
  message: unknown
}

// 一个当前受支持的请求字段:名、类型、是否必带、一句说明。
export interface CheckCallField {
  description?: unknown
  name: unknown
  required?: boolean
  type: unknown
}

export interface CheckCallIn {
  execConfigId?: number | null
  execConfigMode?: unknown | null
  kind?: "standard" | "raw" | "adhoc"
  participantOverrides?: Array<ParticipantOverride> | null
  scenarioId?: unknown | null
  schemeId?: unknown | null
  stepTo?: number | null
}

export interface CheckCallOut {
  allowAdhoc: boolean
  blocking?: Array<CheckCallBlocking>
  example: Record<string, unknown>
  fields: Array<CheckCallField>
  kind: "standard" | "raw" | "adhoc"
  notes: Array<unknown>
  path: unknown
  precheck?: Record<string, unknown> | null
  runnable?: boolean | null
  scopeMissing?: Array<Record<string, unknown>>
  tokenKind: unknown
}

export interface CheckDecl {
  on?: CheckSelector
  strategy: Record<string, unknown>
}

export interface CheckSelector {
  bracket?: Bracket | null
  refs?: Array<unknown>
  tags?: Array<unknown>
}

// 组合条目。原有组合:``{service, alias}``(一条一服务);参与者组合:
// ``{service, participants}``(参与者键 → 身份条目名)。``alias`` 与
// ``participants`` 按代次二选一 —— 哪一种由行的 ``kind`` 定,不在这里收窄:
// 空串/形状违例由服务层统一给出 422(域码归一,而非 pydantic 校验清单)。
// 「两样至少带一样」只写进契约 schema(``anyOf`` 各自 required),运行时不另
// 校验 —— 加了就是通用 422 清单,不再是域码;前端的契约校验器据此拒绝
export interface ComboEntry {
  alias?: unknown | null
  participants?: Record<string, unknown> | null
  service: unknown
}

export interface ComboEntryDiagnosis {
  alias?: unknown | null
  aliasRegistered?: boolean
  baseMatch?: boolean
  instanceCount?: number
  myAccountsLoaded?: boolean
  ok?: boolean
  participantKey?: unknown | null
  projectAccountsAvailable?: boolean
  service?: unknown | null
  system?: unknown | null
}

// composition 的成员行:顺序即列表顺序(聚合发起序/串联链路序/
// 扇出源在首位);role 见 suite_members.role。
export interface CompositionMemberIn {
  role?: "main" | "before" | "after"
  scenarioId: unknown
}

// confirm_no_combo:明确确认无组合语义并提供理由(审计留痕)。
export interface ConfirmNoComboIn {
  expectedRevision: number
  reason: unknown
}

export interface ConstantEntryCreateIn {
  description?: unknown
  entry_kind: "literal" | "generator"
  name: unknown
  spec?: Record<string, unknown> | null
  value?: unknown
}

export interface ConstantEntryOut {
  created_at: unknown
  description: unknown
  entry_kind: "literal" | "generator"
  id: number
  name: unknown
  spec?: Record<string, unknown> | null
  updated_at: unknown
  value?: unknown
}

// PATCH 语义: None = 不改(与 auth_sessions 一致);校验依赖行的 entry_kind,在 router 层做。
export interface ConstantEntryPatchIn {
  description?: unknown | null
  spec?: Record<string, unknown> | null
  value?: unknown
}

// M4 Page 信封(§6.3):常量池列表从全量裸数组迁信封。
export interface ConstantListOut {
  items: Array<ConstantEntryOut>
  page?: number
  pageSize?: number
  total?: number
}

// 一条账户引用的读面:条目名 + 账号名(``masked`` = 账号名对这位读者
// 隐去;``exists`` 假 = 账户行已删)。系统 / 环境取自快照里的引用,不拿
// 账户行的现值补;``envLabel`` 是环境现名(只为好认)。不出 account_id /
// credential_version / 口令。
export interface ContextAccountOut {
  entry: unknown
  envId?: number | null
  envLabel?: unknown | null
  exists?: boolean
  isDefault?: boolean
  loginUrl?: unknown | null
  masked?: boolean
  system?: unknown | null
  username?: unknown | null
}

export interface ContextAddressOut {
  alias?: unknown | null
  service: unknown
  source?: unknown | null
  url?: unknown | null
}

// 按步骤的 carry 面:第几步(0-based)→ 可 carry 的字段与契约类型。
export interface ContextCarryStepOut {
  fields?: Record<string, unknown>
  step: number
}

export interface ContextExecConfigOut {
  id?: number | null
  revision?: number | null
  source?: unknown | null
}

// 行级 ``@slot`` 覆盖:槽 → 条目 → 账户(按数据行注入的那一份)。
export interface ContextRowBindingOut {
  entry: unknown
  envId?: number | null
  envLabel?: unknown | null
  exists?: boolean
  masked?: boolean
  slot: unknown
  system?: unknown | null
  username?: unknown | null
}

export interface CreateIn {
  kind: "scenario" | "suite"
  sourceId: unknown
}

export interface DataSet {
  datasetId: unknown
  description?: unknown
  name: unknown
  rowCount?: number
  rows?: Array<Record<string, unknown>>
  scenarioId: unknown
  varUnlocks?: Array<unknown>
}

// Request body for POST /scenarios/{scenarioId}/data-sets and PUT /data-sets/{id}.
export interface DataSetDraft {
  description?: unknown
  name: unknown
  rows?: Array<Record<string, unknown>>
  varUnlocks?: Array<unknown>
}

// 行级数据集选择(spec v3 §4):datasetId + rowIndexes(0-based,
// 与编辑器行号一致;缺省/空 = 整库)。RunRequest/RunScheme 的权威
// 选择键;旧 dataSetIds 保留为兼容读(两键同发本键优先)。
export interface DataSetSelection {
  datasetId: unknown
  rowIndexes?: Array<number>
}

// Lightweight view used in list endpoints (preview[0:3]).
export interface DataSetSummary {
  datasetId: unknown
  name: unknown
  preview?: Array<Record<string, unknown>>
  rowCount?: number
  scenarioId: unknown
}

// 一条调试会话命令(字段形状生成自执行器;成对红线手写)。
export interface DebugCommand {
  kind: Kind
  path?: unknown | null
  value?: unknown
  variable?: unknown | null
}

export interface DebugCommandOut {
  accepted: boolean
  output?: Array<unknown>
}

export interface DebugSpec {
  breakpoints?: Array<unknown>
  pause?: Pause
  wait_timeout?: number | null
}

export interface DecisionIn {
  path: unknown
  removed?: boolean
  service: unknown
  sourceValue?: unknown | null
  use: "source" | "project"
}

export interface DefaultsIn {
  defaults?: Record<string, _CarryEntryValue | _CarryEntryRemoved>
}

export interface DefaultsOut {
  defaults?: Record<string, CarryEntryValueOut | CarryEntryRemovedOut>
  scope?: unknown | null
  scopeId?: number | null
}

export interface DeploymentIn {
  baseService: unknown
  baseUrl: unknown
  envId: number
}

export interface DeploymentOut {
  baseService: unknown
  baseUrl: unknown
  envId: number
  id: number
}

export interface DeploymentPatch {
  baseUrl: unknown
}

export interface DriftReport {
  plateReachable?: boolean
  scope?: unknown | null
  scopeId?: number | null
  services?: Array<ServiceDrift>
}

export interface EnvironmentCreate {
  description?: unknown
  lines?: Record<string, unknown>
  name: unknown
}

// 标签 → 环境定义(「标签即环境」)。
export interface EnvironmentResolveIn {
  name: unknown
}

export interface EnvironmentUpdate {
  description?: unknown | null
  lines?: Record<string, unknown> | null
  name?: unknown | null
}

export interface EnvironmentView {
  description: unknown
  id: number
  is_default?: boolean
  lines?: Record<string, unknown>
  name: unknown
  owner_id?: number | null
}

// 项目执行配置的行能力位(授权体系切片 2b,登记在 ``authz/row_rules`` 的
// ``exec_config``):与改 / 删 / 设默认三个端点的门同一次登记。被订阅绑定的
// 行删不掉是资源态,不进位(端点回 409 ``exec_config_in_use``)。
export interface ExecConfigCapabilities {
  delete: boolean
  edit: boolean
  setDefault: boolean
}

export interface ExecConfigCopyIn {
  name: unknown
}

export interface ExecConfigCreate {
  description?: unknown
  isDefault?: boolean
  name: unknown
  systems?: Array<SystemSubConfig>
  tags?: Array<unknown>
}

export interface ExecConfigUpdate {
  description?: unknown | null
  expectedRevision: number
  name?: unknown | null
  systems?: Array<SystemSubConfig> | null
  tags?: Array<unknown> | null
}

export interface ExecConfigView {
  capabilities?: ExecConfigCapabilities | null
  description?: unknown
  id: number
  isDefault: boolean
  name: unknown
  revision?: number
  scope?: unknown
  systems: Array<SystemSubConfig>
  tags?: Array<unknown>
}

// 执行记录三个动作的资格(授权体系实现方案 §4.6,切片 1g-③):由后端
// 求值,前端据此显隐按钮,不再按发起人或状态自推。
// 
// 只回答资格,不含状态类的资源约束:``cancel`` 还要行上的 ``cancelable``
// (执行处于可取消的状态);``delete`` 要求执行已收口(端点 409
// ``execution_not_terminal``)。``rerun`` 是「按这条记录重新发起」的资格:
export interface ExecutionCapabilities {
  cancel?: boolean
  delete?: boolean
  rerun?: boolean
}

// ``GET /executions/{id}/context``:派发时冻结的执行上下文的脱敏投影。
// ``recorded`` 假 = 这条执行没有快照(旧行);``shape`` = none / cases /
// unit / integration / unknown。
export interface ExecutionContextOut {
  accounts?: Array<ContextAccountOut>
  addresses?: Array<ContextAddressOut>
  carryRules?: Record<string, unknown>
  carrySteps?: Array<ContextCarryStepOut>
  circled?: Array<unknown>
  credProjectId?: number | null
  env?: Record<string, unknown> | null
  execConfig?: ContextExecConfigOut | null
  participantOverrides?: Array<Record<string, unknown>>
  recorded: boolean
  rowBindings?: Array<ContextRowBindingOut>
  shape: unknown
  slotMap?: Record<string, unknown>
}

// 列表行形态(M1 响应投影,PG迁移方案 §2.2 债 4 补刀):去 ``config``
// —— ``config_json`` 是凭证引用面(injectedAuths/serviceBindings),整列
// 随每行列表下发是敏感面泄漏;详情页保留完整 ``config``。
// 
// ``config_summary`` 是列表 UI 既有的四个非敏感展示字段的窄投影
// (schemeName/nRuns/parallel/stepTo/authFailFast),不携带凭证引用。
export interface ExecutionListItemOut {
  baseline_block?: unknown | null
  baseline_eligible?: boolean
  batch_id?: unknown | null
  cancel_note?: unknown | null
  cancel_requested?: boolean
  cancelable?: boolean
  capabilities?: ExecutionCapabilities
  configSummary?: Record<string, unknown>
  consecutive_failures?: number
  failed: number
  finished_at: unknown | null
  has_scenario_snapshot?: boolean
  id: number
  m2_hash?: unknown | null
  owner_name?: unknown
  passed: number
  plate_pins?: Record<string, unknown> | null
  scenario_deleted?: boolean
  scenario_display_name?: unknown
  scenario_id: unknown | null
  skipped?: number
  source_type?: unknown
  started_at: unknown | null
  status: unknown
  suite_id?: number | null
  total_runs: number
}

// Page 信封(§4.1):既有 {items,total} 补齐 page/pageSize 即向后兼容。
// 
// ``failedTotal``:与 ``total`` 同筛选口径的失败单数 —— 前端
// 筛选行的「共 N 条 · 失败 M 条」原先 N 是全量、M 却只数当前页,分页后
// 口径打架;由服务端一次 count 给全口径值。
export interface ExecutionListOut {
  failedTotal?: number
  items: Array<ExecutionListItemOut>
  page?: number
  pageSize?: number
  total: number
}

export interface ExecutionOut {
  baseline_block?: unknown | null
  baseline_eligible?: boolean
  baseline_evidence?: Record<string, unknown> | null
  batch_id?: unknown | null
  cancel_note?: unknown | null
  cancel_requested?: boolean
  cancelable?: boolean
  capabilities?: ExecutionCapabilities
  client_ref?: unknown | null
  config: Record<string, unknown>
  consecutive_failures?: number
  current_plate?: Record<string, unknown> | null
  error?: unknown | null
  failed: number
  finished_at: unknown | null
  has_scenario_snapshot?: boolean
  id: number
  identity_mode?: unknown | null
  m2_hash?: unknown | null
  ownerName?: unknown | null
  passed: number
  plate_pins?: Record<string, unknown> | null
  scenario_deleted?: boolean
  scenario_display_name?: unknown
  scenario_id: unknown | null
  skipped?: number
  source_revision?: unknown | null
  source_type?: unknown
  started_at: unknown | null
  status: unknown
  suite_id?: number | null
  token_id?: number | null
  token_name?: unknown | null
  total_runs: number
}

// 行级状态(spec §9.1)— registry(asdict 的 snake_case)与 JSONL
// 回放(camelCase 键)两种输入都收(populate_by_name),响应按别名
// 序列化为 camelCase。
export interface ExecutionRowOut {
  caseDir?: unknown
  datasetId?: unknown | null
  datasetName?: unknown | null
  finishedAt?: unknown | null
  injectionId?: unknown | null
  rep?: number
  rowIndex?: number
  runError?: unknown | null
  seq: number
  serverSlot?: number | null
  startedAt?: unknown | null
  status: unknown
}

// M6(债 5):行级分页信封 —— {items,total,page,pageSize}。
export interface ExecutionRowsOut {
  items: Array<ExecutionRowOut>
  page?: number
  pageSize?: number
  total?: number
}

// 执行记录顶部 KPI 带(执行设计 §3.5/§4.1):Execution 计数器/时间戳
// 就能算的那部分 — 行级分布(耗时分布/失败原因构成)不落库,不在本
// 响应里(§0 纪律 3:跨执行聚合不出来,等行级落库)。口径 = 查询者自己
// 的执行(§5.1:执行的可见范围只有自己跑的,owner 隔离不因聚合放开)。
export interface ExecutionSummaryOut {
  activeExecutions?: number
  avgDurationSec?: number | null
  failedRuns?: number
  passRate?: number | null
  passedRuns?: number
  repeatFailureScenarios?: number
  todayExecutions?: number
  totalExecutions?: number
  totalRuns?: number
  windowDays?: number
}

// 导出/预览的运行方案覆盖层(spec §8)。dataSetIds 有意不收 —
// 导出是场景级产物,行级展开是非目标。环境显式位已随 §8.2 退役
// (导出地址按身份标签 > 项目默认 > 平台默认解析)。
export interface ExportOverlay {
  serviceBindings?: Record<string, ServiceBinding>
}

// §3.5 配置编辑校验入参:step 的 field_states 增量(可空)。
export interface FieldStatesValidateRequest {
  field_states?: Record<string, unknown>
}

// 公共模板 fork 入参(D8,1C):目标项目缺省 = 本人默认私有空间;
// 显式 = 有写入权限的普通项目(公共项目 422 —— 内容进公共项目只有
// 「发布」一条路)。name 缺省沿用源模板名。
export interface ForkIn {
  name?: unknown | null
  projectId?: number | null
}

export interface GateDecl {
  metric: Metric
  op?: Op
  value: number
}

// 编排裁剪控制(重构方案):only = 试跑选中段(所选单元 + 传递
// 上游,make 语义);toNode = 串联只跑到某一步。fromNode 刻意不收 ——
// 执行器 from_node 切片要求被跳过的上游输出由外部提供,平台无从提供。
export interface GraphControlSpec {
  only?: Array<unknown>
  toNode?: unknown | null
}

// C5:suite 编排执行规格(D-6 保留横切面:gates/checks 可选)。
export interface GraphSpec {
  after?: Array<GraphUnitSpec>
  before?: Array<GraphUnitSpec>
  checks?: Array<CheckDecl>
  control?: GraphControlSpec | null
  gates?: Array<GateDecl>
  mode?: "aggregate" | "compose" | "fanout" | "chain"
  nRuns?: number
  parallel?: number
  serviceBindings?: Record<string, ServiceBinding>
  units: Array<GraphUnitSpec>
}

// C5:编排单元 —— 一个平台场景在 graph 里的一个节点。
export interface GraphUnitSpec {
  injectionEntryIds?: Array<unknown>
  inputs?: Record<string, unknown>
  map?: Record<string, unknown>
  nRuns?: number
  needs?: Array<unknown>
  participantOverrides?: Array<ParticipantOverride> | null
  ref: unknown
  repeat?: number
  row?: Record<string, unknown> | null
  scenarioId: unknown
  schemeId?: unknown | null
  serviceBindings?: Record<string, ServiceBinding>
  shared?: unknown | null
}

export interface GridEndpoint {
  caseCount?: number
  id: unknown
  lastRunAt?: unknown | null
  method?: unknown
  name?: unknown
  path?: unknown
  signals?: GridSignals
}

// 四格状态条(§2.3)。位置固定:①需求 ②用例 ③最近执行 ④适配告警。
export interface GridSignals {
  alarm?: boolean
  cases?: boolean
  lastRun?: unknown | null
  req?: unknown | null
}

// 顶部统计条(§2.1)。`noRequirement` 随 P2 reference dim 再加。
export interface GridStats {
  hasAlarm?: number
  neverRun?: number
  noCases?: number
  total?: number
}

export interface GroupIn {
  bucket: "mine" | "public" | "project"
  filters?: Record<string, unknown>
  name: unknown
  projectId?: number | null
  q?: unknown
}

export interface GroupListOut {
  items: Array<GroupOut>
}

export interface GroupOut {
  createdAt?: unknown
  filters?: Record<string, unknown>
  id: unknown
  name: unknown
  q?: unknown
}

export interface HTTPValidationError {
  detail?: Array<ValidationError>
}

// 未读分享(悬浮标签数据源)。
// 
// 前端以 Set<resourceId> 维护,列表行渲染 O(1) 查找;销账走
// POST /read(按 id)。
export interface HandoffUnreadItem {
  id: number
  resourceId: unknown
  senderName?: unknown | null
}

export interface HandoffUnreadOut {
  items?: Array<HandoffUnreadItem>
}

export interface HolderIn {
  userId: number
}

// 反查面板 · 引用该账户的身份条目行。
export interface IdentityRefItem {
  aliasName: unknown
  baseService: unknown
  envId: number
  refMode?: unknown
  refUsername?: unknown | null
  scenarioRefs?: ScenarioRefsOut
}

// 批量导入目录服务(空 = 全部未登记)。
export interface ImportCatalogIn {
  names?: Array<unknown>
}

// 导入结果:created / skipped(已登记或不在目录)+ 剩余未登记。
export interface ImportCatalogOut {
  created?: Array<unknown>
  plateReachable?: boolean
  skipped?: Array<unknown>
  unregistered?: Array<unknown>
}

export interface InstanceCredentialMatchOut {
  envId: number
  instances?: Array<MatchInstanceOut>
}

// 创建实例时可选携带的一条调用身份。
export interface InstanceIdentityIn {
  aliasName: unknown
  display?: unknown
  refMode?: "default" | "username"
  refUsername?: unknown
}

// 实例下的调用身份条目(不含账户/密码)。
export interface InstanceIdentityOut {
  aliasName: unknown
  display?: unknown
  refMode?: "default" | "username"
  refUsername?: unknown
}

// 实例改标签(环境降级交互;标签即环境)。
// 
// 目标环境二选一:``envId``(既有环境)或 ``envTag``(自由标签,不存在
// 则自动登记为环境定义)。登录口/版本线/说明随行;API 地址
// (deployments)与身份条目按各自环境维护,不随搬移。
export interface InstanceMove {
  envId?: number | null
  envTag?: unknown | null
}

export interface InstanceOut {
  envId: number
  envName?: unknown
  groupId?: unknown
  line?: unknown
  loginUrl?: unknown
  note?: unknown
  system: unknown
  tags?: Array<unknown>
  updatedAt?: unknown | null
}

export interface InstancePut {
  line?: unknown | null
  loginUrl?: unknown | null
  note?: unknown | null
}

// 实例标签集合(多枚;整组一次提交)。
export interface InstanceTagsIn {
  tags: Array<unknown>
}

export interface InvalidateIn {
  note?: unknown | null
}

export interface JoinIn {
  projectId: number
}

// 裁决面多带申请人。
export interface JoinRequestApplicantOut {
  capabilities?: JoinRequestCapabilities | null
  createdAt?: unknown | null
  decidedAt?: unknown | null
  displayName: unknown
  id: number
  projectId: number
  projectName: unknown
  reason?: unknown
  role?: unknown | null
  status: unknown
  userId: number
  username: unknown
}

// 申请行的能力位(授权体系切片 2b,登记在 ``authz/row_rules`` 的
// ``join_request``):与批准 / 驳回 / 撤回三个端点的门同一次登记。裁决清单里
// 的行恒为待审批,位只随项目生命周期变;「我的申请」里在待审批的本人申请上
// 撤回位为真。
export interface JoinRequestCapabilities {
  approve: boolean
  reject: boolean
  withdraw: boolean
}

// 加入入口的回答:``joined``(直接成了成员)| ``pending``(已提交申请)。
export interface JoinResultOut {
  outcome: "joined" | "pending"
  projectId: number
}

export type Kind = "continue" | "step" | "abort" | "read" | "write" | "patch" | "retry" | "skip"

export interface LogSelector {
  category?: unknown | null
  level?: unknown | null
}

// Payload for POST /auth/login.
export interface LoginIn {
  password: unknown
  username: unknown
}

export interface MatchAddrOut {
  baseUrl: unknown
  service: unknown
}

export interface MatchCredOut {
  id: number
  isDefault: boolean
  username: unknown
}

export interface MatchInstanceOut {
  addresses?: Array<MatchAddrOut>
  line?: unknown | null
  loginUrl?: unknown | null
  personalCount?: number
  projectCredentials?: Array<MatchCredOut>
  system: unknown
  tags?: Array<unknown>
}

// Response shape for GET /auth/me.
export interface MeOut {
  capabilities?: Array<unknown>
  must_change_password?: boolean
  projects?: Array<Record<string, unknown>>
  user: UserPublic
}

// 成员行上请求者能做的动作(授权体系实现方案 §4.6,切片 2a):后端按
// 表 D 求值下发,前端据此渲染改角色下拉、移除与退出入口,不再由前端拿
// 「管得了成员」一刀切。``changeRole`` / ``remove`` = 请求者管得了成员,且
// 目标不是末位有效项目管理员;``leave`` 只在本人的行上为真(任意成员可
// 自助退出,末位有效项目管理员除外)。
export interface MemberCapabilities {
  changeRole?: boolean
  leave?: boolean
  remove?: boolean
}

export interface MemberIn {
  role?: "admin" | "member" | "user"
  userId: number
}

export interface MemberOut {
  addedAt?: unknown | null
  blockedReason?: unknown | null
  capabilities?: MemberCapabilities
  displayName: unknown
  grantableRoles?: Array<unknown>
  role: unknown
  scenarioCount?: number
  suiteCount?: number
  userId: number
  username: unknown
}

export interface MemberPatchIn {
  role: "admin" | "member" | "user"
}

export interface MemberRow {
  addedAt?: unknown | null
  displayName?: unknown | null
  isActive: boolean
  role: unknown
  soleAdmin: boolean
  userId: number
  username: unknown
}

// 所在的一个普通项目与在其中的角色。``soleAdmin`` = 他是这个项目唯一
// 有效的项目管理员(停用或删除他之前要知道的事)。
export interface Membership {
  addedAt?: unknown | null
  projectId: number
  projectName: unknown
  role: unknown
  soleAdmin: boolean
  status: unknown
}

export type Metric = "pass_rate" | "fail_count" | "total" | "avg_duration_ms" | "max_duration_ms"

export interface NotificationListOut {
  items: Array<NotificationOut>
  page?: number
  pageSize?: number
  total?: number
  unread: number
}

export interface NotificationOut {
  batchId?: unknown | null
  body: unknown
  created_at: unknown
  id: number
  link?: unknown | null
  readAt?: unknown | null
  title: unknown
  type: unknown
}

export type Op = "eq" | "ne" | "gt" | "gte" | "lt" | "lte"

export interface OpCreateIn {
  datasetId?: unknown | null
  opType: unknown
  payload?: Record<string, unknown>
  scenarioId?: unknown | null
}

export interface OpOut {
  appliedAt?: unknown | null
  batchId: unknown
  datasetId?: unknown | null
  datasetName?: unknown | null
  id: number
  note?: unknown | null
  opType: unknown
  payload?: Record<string, unknown>
  scenarioDisplayName?: unknown | null
  scenarioId?: unknown | null
  status: unknown
}

// PATCH /ops/{id} 请求体:payload 整包替换(仅 pending 可改)。
export interface OpPatchIn {
  payload?: Record<string, unknown>
}

// Platform rendering/orchestration container.
// 
// steps is index-aligned with definition.steps (same order, same length).
// resourceMeta is name-aligned with definition.resource keys.
// (runSchemes sidecar 键已随阶段④下线 — 方案不经场景 payload,唯一
// 读写面是 /run-schemes CRUD;存量 payload 中的同键被 extra=ignore
export interface Orchestration {
  resourceMeta?: Record<string, unknown>
  steps?: Array<StepOrchestration>
}

// 入站参数槽位(入站执行参数设计 2026-11-13 §2.1)。
// 
// 契约上移场景级(assertion_registry 同款先例):「这个场景允许外部
// 填什么」是场景的属性。``name`` 必须命中 definition.config.vars 的
// 已声明标量键(写时校验,scenario_store create/PUT 双跑;生成式
// spec 变量不可指 —— data_set_store._scalar_vars 调色板口径)。
export interface ParamSlot {
  description?: unknown
  maxLength?: number
  name: unknown
  pattern?: unknown | null
  required?: boolean
  type?: "string" | "number" | "boolean"
}

// 请求级的临时调整(第三步第三片,Q05「仅本次使用」):场景声明的一个
// 「参与者 × 服务」这一次用哪个身份条目。``key`` / ``service`` = 场景
// ``config.participants`` 里的键与声明服务(二者定位到标签
// ``p-<键>-<服务>``);``identity`` = 登记的身份条目名(``aliasName``,与
// 生效预览参与者行的 ``identity`` 同一个名字)。解析与校验只在
// ``execution_context.resolve_effective_context`` 一处,三个入口
export interface ParticipantOverride {
  identity: unknown
  key: unknown
  service: unknown
}

export type Pause = "none" | "on_failure" | "every_step"

export interface PendingJoin {
  createdAt: unknown
  displayName?: unknown | null
  id: number
  userId: number
  username: unknown
}

export interface PendingPromotion {
  applicantId: number
  applicantName: unknown
  createdAt: unknown
  id: number
  kind: unknown
  sourceId: unknown
}

// 连通测速结果(服务配置管理抽屉)。
// 
// ``ok`` 只表示「拿到了 HTTP 响应」—— 401/404 也是可达,与拨测
// (auth_probe,验登录态)语义不同,别混用。
export interface PingOut {
  latencyMs?: number | null
  message?: unknown
  ok: boolean
  statusCode?: number | null
}

// 「这条用例 × 这个方案」预检入参(执行设计 §1.6)。
export interface PrecheckItem {
  credentialSource?: "personal" | "project" | null
  execConfigContract?: unknown | null
  execConfigId?: number | null
  execConfigMode?: unknown | null
  expectedRevision?: number | null
  expectedSchemeUid?: unknown | null
  participantOverrides?: Array<ParticipantOverride> | null
  scenarioId: unknown
  schemeBatch?: boolean
  schemeId: unknown
  serviceBindings?: Record<string, ServiceBinding> | null
}

// 单条预检结论。字段全部是「这条方案配置」的事实,不是用例状态。
export interface PrecheckResult {
  ambiguousAuths?: Array<unknown>
  batchFacts?: SchemeBatchFacts | null
  builtinAuthShadowed?: Array<unknown>
  checkError?: Record<string, unknown> | null
  contextError?: Record<string, unknown> | null
  danglingEntryIds?: Array<unknown>
  deadDatasetIds?: Array<unknown>
  envConflicts?: Array<Record<string, unknown>>
  envContext?: Record<string, unknown> | null
  envMixed?: boolean
  envUnspecified?: boolean
  envWarnings?: Array<unknown>
  execConfigError?: Record<string, unknown> | null
  execConfigId?: number | null
  execConfigSource?: unknown | null
  found?: boolean
  inputCredential?: unknown | null
  loginMissing?: Array<Record<string, unknown>>
  missingAuths?: Array<unknown>
  notCircled?: Array<unknown>
  outOfScopeTargets?: Array<Record<string, unknown>>
  participantGaps?: Array<Record<string, unknown>>
  participantOverrides?: Array<Record<string, unknown>>
  projectAmbiguousAuths?: Array<unknown> | null
  projectMissingAuths?: Array<unknown> | null
  repairBlocked?: boolean
  repairCode?: unknown | null
  repairReason?: unknown | null
  repairRevision?: number | null
  resourceVersion?: unknown | null
  scenarioId: unknown
  scenarioRevision?: number | null
  schemeFound?: boolean
  schemeId: unknown
  schemeValid?: boolean
  scopeMissing?: Array<Record<string, unknown>>
  unboundServices?: Array<unknown>
}

export interface PrefIn {
  value: unknown
}

export interface PrefMapOut {
  items: Record<string, Record<string, unknown>>
}

export interface PrefOut {
  key: unknown
  value: Record<string, unknown>
}

// off 可选值 = 本人可关闭的类型(``switchable_types``:创建期词表 −
// 授权类;词表/开关/前端标签三处同一清单)。S7.4 起 Literal 放宽为裸
// str、由 PUT 按清单过滤 —— 存量偏好里的退役类型(share_ref_* 四型)
// 能无损回存(静默滤除),不再被收窄后的枚举 422 拒收;授权类通知
// 不可关闭(议题 16),带上同样静默滤除。
export interface PrefsIn {
  off?: Array<unknown>
}

// 按 type 通知开关;off 列表之外的类型全部开着。
export interface PrefsOut {
  off: Array<unknown>
}

export interface PreviewPlateError {
  message: unknown
  path: unknown
}

// POST /scenarios/preview-plate 请求体:ScenarioDraft + 可选 overlay。
// 
// ``overlay`` 不传 → 与旧 ScenarioDraft 行为完全一致(向后兼容,
// spec §8);传入则 convert 产物经 materialize_run_copy 物化(明文
// 绑定/凭证注入 POST-convert 位点,不过 plate)。
export interface PreviewPlateIn {
  assertion_registry?: Record<string, unknown>
  authDrafts?: Array<AuthDraftIn> | null
  definition: Record<string, unknown>
  orchestration?: Orchestration
  overlay?: ExportOverlay | null
  paramSlots?: Array<ParamSlot>
  paramsStrict?: boolean
  ui?: Record<string, unknown>
}

// Return shape for POST /scenarios/preview-plate.
// 
// 导出场景时前端用 ``converted`` 字段拿 Plate 转换后的"可执行"用例结构
// (已合并 config/services/setup/teardown,字段归一化) — 这就是 GIMBAL
// 实际运行时的输入。``errors`` 是 Plate 返回的字段级校验错。
export interface PreviewPlateResponse {
  converted?: Record<string, unknown> | null
  errors?: Array<PreviewPlateError>
  ok: boolean
}

// 探测上下文入参(草稿探测,不落库):``name`` 缺省跳过候选探测;
// entries 至多 64(与组合条目上限同)。``kind`` = 草稿的代次:同名候选
// 得是同代次、签名一致才算可复用(缺省原有组合;未知的 422)。
export interface ProbeContextIn {
  entries?: Array<ProbeEntry>
  kind?: unknown
  name?: unknown | null
}

export interface ProbeContextOut {
  entries?: Array<ComboEntryDiagnosis>
  exactMatch?: boolean
  matchingComboId?: number | null
  nameExists?: boolean
  projectId: number
}

// 探测草稿的一条条目(与 :class:`ComboEntry` 同形:原有组合带 alias,
// 参与者组合带 participants)。
export interface ProbeEntry {
  alias?: unknown | null
  participants?: Record<string, unknown> | null
  service: unknown
}

// §3.1 契约:服务集成 / 关联文档 / 快捷链接共用只读绑定面。
export interface ProjectBindingOut {
  category: "service" | "document" | "link"
  detail?: unknown | null
  name: unknown
  sortOrder?: number
  url: unknown
}

export interface ProjectBindingsOut {
  items?: Array<ProjectBindingOut>
}

// 项目目录里给非成员的行(切片 3):普通项目对全体登录用户列出名称、
// 描述、成员数 —— 列得出不等于进得去,详情与内容仍按成员关系拒绝,所以
// 这一行没有 behaviors、内容计数与配置。显式构造,键集固定(测试断言
// 完整键集合)。
export interface ProjectCatalogEntry {
  description: unknown
  id: number
  joinMode: unknown
  kind: unknown
  memberCount?: number
  myRole?: unknown | null
  name: unknown
  status: unknown
}

// §9 ProjectConfigurationSummary:非秘密配置摘要(不返回秘密)。
export interface ProjectConfigurationSummary {
  defaultEnvironmentId?: number | null
  defaultEnvironmentName?: unknown | null
}

// §9 ProjectContext:前端 ProjectLayout 的统一上下文入口。
// 
// effectivePermissions = 表 C 的项目级行为投影(``project_behaviors()``,
// 已按生命周期冻结)—— 项目内动作的唯一出口;capabilities = 容器能力
// 矩阵(§7)。不返回秘密或全部对象级权限;行上的按钮读行能力位,对象
// 状态约束由资源接口及后端实时判断。``myRole`` 只用于展示与筛选文案。
export interface ProjectContextOut {
  capabilities: Record<string, boolean>
  configuration: ProjectConfigurationSummary
  effectivePermissions: Record<string, boolean>
  entries: ProjectEntriesOut
  id: number
  isDefault: boolean
  kind: unknown
  myRole?: unknown | null
  name: unknown
  status: unknown
  uid: unknown
}

export interface ProjectCreateIn {
  description?: unknown
  firstAdminUserId?: number | null
  kind?: "private" | "normal"
  name: unknown
}

// 项目凭证的行能力位(授权体系切片 2b,登记在 ``authz/row_rules`` 的
// ``project_credential``):与改 / 删 / 设默认 / 拨测四个端点的门同一次登记
// (都是 ``credential.manage``:项目管理员;归档起冻结)。
export interface ProjectCredentialCapabilities {
  delete: boolean
  edit: boolean
  probe: boolean
  setDefault: boolean
}

export interface ProjectCredentialListOut {
  items?: Array<ProjectCredentialOut>
}

// 项目池账户的回包:比个人池的 ``AuthAccountOut`` 多一个行能力位。
// 个人池没有项目上界,不带这个键(另一份模型,不动)。
export interface ProjectCredentialOut {
  accountFields?: Record<string, unknown>
  capabilities: ProjectCredentialCapabilities
  created_at: unknown
  envId: number
  expires_in?: number
  id: number
  identityRefCount?: number
  isDefault?: boolean
  loginUrl?: unknown
  password_masked?: unknown
  scenarioRefCount?: number
  source?: "personal" | "project"
  system: unknown
  token_type?: unknown
  updated_at: unknown
  username: unknown
}

// 新入口按本项目的开放状态(改造计划 S15;``services/entry_flags``):不是
// 授权,只决定界面走哪套规则、后端认不认新请求面。
// 
// contractV2 = 新工作选择(新版交互契约 v2:跟随项目默认时完整换用 + 预检
// 证据链);schemeBatch = 同场景多方案的批量发起(要求 v2 也开,否则恒假);
// schemeEdit = 新方案编辑(新界面 + 新编辑命令 PATCH;关 = 兼容区整稿保存)。
export interface ProjectEntriesOut {
  contractV2: boolean
  schemeBatch: boolean
  schemeEdit: boolean
}

export interface ProjectJoinRequestOut {
  capabilities?: JoinRequestCapabilities | null
  createdAt?: unknown | null
  decidedAt?: unknown | null
  id: number
  projectId: number
  projectName: unknown
  reason?: unknown
  role?: unknown | null
  status: unknown
}

export interface ProjectOut {
  behaviors: Record<string, boolean>
  createdAt?: unknown | null
  createdBy?: unknown
  defaultEnvironmentId?: number | null
  defaultEnvironmentName?: unknown | null
  description: unknown
  id: number
  isDefault?: boolean
  joinMode?: unknown | null
  kind: unknown
  memberCount?: number
  myRole?: unknown | null
  name: unknown
  pendingPromotions?: number
  scenarioCount?: number
  status?: unknown
  suiteCount?: number
  taskCount?: number
  uid?: unknown
}

export interface ProjectPatchIn {
  description?: unknown | null
  name?: unknown | null
}

// 项目授权画像:仅普通项目,不含任何内容数据。``capabilities`` 是这类
// 容器的能力开关;``rowFeatures`` 是逐位的行级功能开关。
export interface ProjectProfileOut {
  capabilities: Record<string, boolean>
  createdAt: unknown
  id: number
  joinMode?: unknown | null
  joinRequests: Array<PendingJoin>
  members: Array<MemberRow>
  name: unknown
  promotions: Array<PendingPromotion>
  rowFeatures: Array<RowFeatureState>
  status: unknown
  tokens: Array<ProjectTokenRow>
}

// 项目作用域创建:定义接受内嵌 definition 或顶层展开(与全局面
// 同形);``public`` 旗标拒绝(422,不静默忽略)。
export interface ProjectReportCreateIn {
  definition?: Record<string, unknown> | null
  description?: unknown
  name: unknown
  presentation?: Record<string, unknown> | null
  projection?: Record<string, unknown> | null
  selection?: Record<string, unknown> | null
}

// 项目作用域更新(PUT,合并式语义与全局面一致)。
export interface ProjectReportPutIn {
  definition?: Record<string, unknown> | null
  description?: unknown | null
  name?: unknown | null
}

// D5 复制入参:目标由 ``targetProjectId`` 显式指定(缺省不落默认
// 私有空间 —— 与全局复制到我不同语义);``name`` 缺省保留 ``(副本)``
// 后缀行为。
export interface ProjectScenarioCopyIn {
  name?: unknown | null
  targetProjectId?: number | null
}

// §9 ProjectConfigurationSummary 的可写面(默认环境唯一写面)。
// 名称/描述等元数据仍走 ``PATCH /projects/{id}``(切片 7 裁定)。
export interface ProjectSettingsOut {
  defaultEnvironmentId?: number | null
  defaultEnvironmentName?: unknown | null
  joinMode?: "apply" | "direct" | null
  projectId: number
}

// 默认环境(§11 环境链第二位):显式传 null = 清空,未传 = 不动。
// 写门 = 项目设置的行为键 ``project.settings`` + §7 能力门的
// ``project_default_environment``(Public 关闭,显式 403
// ``capability_forbidden``,不给治理旁路)。
export interface ProjectSettingsPatchIn {
  defaultEnvironmentId?: number | null
  joinMode?: "apply" | "direct" | null
}

export interface ProjectTokenAdhocIn {
  allowed: boolean
}

export interface ProjectTokenBrief {
  createdAt: unknown
  expiresAt: unknown
  hint: unknown
  id: number
  kind: unknown
  lastUsedAt?: unknown | null
  name: unknown
  projectId: number
  projectName: unknown
  status: unknown
}

export interface ProjectTokenCreateIn {
  allowAdhoc?: boolean
  callbackUrl?: unknown | null
  name: unknown
  principalId?: number | null
  scope?: ScopeIn
  ttlDays?: number
}

// 项目令牌与它的负责人(现任;待确认的接任人另给)。
export interface ProjectTokenRow {
  expiresAt: unknown
  hint: unknown
  holderId: number
  holderName: unknown
  id: number
  name: unknown
  pendingHolderId?: number | null
  pendingHolderName?: unknown | null
  status: unknown
}

export interface ProjectTransferIn {
  toUserId: number
}

export interface ReadIn {
  ids?: Array<number> | null
}

// rebind_combo:指定合法同区组合。目标组合的绑定授权在服务层复核
// (存在 ∧ 可读 ∧ 同区);候选组合错误按 §20.3 脱敏(不可读 = 不存在,
// 统一 404/422,不成为存在性探针)。
export interface RebindComboIn {
  comboId: number
  expectedRevision: number
}

export interface RefBehavior {
  cells: Record<string, RefCell>
  frozenIn: Array<unknown>
  key: unknown
  life: unknown
  noProject: unknown
}

export interface RefBehaviors {
  keys: Array<unknown>
  matrices: Record<string, RefMatrix>
  table: Array<RefBehavior>
}

// 表 A 的一项:哪几个平台角色持有它。
export interface RefCapability {
  name: unknown
  roles: Array<unknown>
}

// 能力开关:三类容器各是开(True)/ 关(False)/ 不适用(None)。
export interface RefCapabilitySwitch {
  kinds: Record<string, boolean | null>
  name: unknown
}

// 表 C 的一格:备选项的列表,备选项之间是「或」;每个备选项是一串
// 合取项(「且」)。合取项是谓词缩写、``row`` 或表 A 的能力名。
export interface RefCell {
  alternatives: Array<Array<unknown>>
}

// 主体矩阵的一列:代进去求值的主体形态。
export interface RefColumn {
  id: unknown
  owner: boolean
  platformRole: unknown
  role: unknown | null
}

// 某一类容器的主体矩阵:格是 yes / row / platform / no 之一。
export interface RefMatrix {
  cells: Record<string, Record<string, unknown>>
  columns: Array<RefColumn>
}

export interface RefPlatform {
  capabilities: Array<RefCapability>
  roles: Array<RefRole>
}

export interface RefRole {
  capabilities: Array<unknown>
  role: unknown
}

// 行能力参照的一行:某一对象类型上的某一位在各主体下的求值结果。
export interface RefRowBit {
  bound: unknown | null
  cells: Record<string, unknown>
  conditions: Array<unknown>
  feature: unknown
  frozenIn: Array<unknown>
  jwtOnly: boolean
  life: unknown | null
}

// 行能力参照:全对象类型 × 七种主体形态(直接调 row_caps.bit 纯求值)。
export interface RefRowCapabilities {
  columns: Array<RefRowColumn>
  factLabels: Record<string, unknown>
  objects: Array<RefRowObject>
}

// 行能力参照矩阵的一列:容器 × 主体形态(JWT 用户)。
export interface RefRowColumn {
  id: unknown
  kind: unknown
  maintainer: boolean
  owner: boolean
  platformRole: unknown
  role: unknown | null
}

export interface RefRowFeature {
  feature: unknown
  kinds: Record<string, boolean>
  objectType: unknown
}

// 某一对象类型的行能力参照矩阵。
export interface RefRowObject {
  bits: Array<RefRowBit>
  objectType: unknown
  tokenNarrowing: unknown | null
}

// 整类随模块开关的对象类型:它的每个位跟着哪一个能力开关。
export interface RefRowType {
  capability: unknown
  objectType: unknown
}

export interface RefSwitches {
  capabilities: Array<RefCapabilitySwitch>
  kinds: Array<unknown>
  rowFeatures: Array<RefRowFeature>
  rowTypes: Array<RefRowType>
}

// Payload for POST /auth/refresh.
export interface RefreshIn {
  refresh_token: unknown
}

// Payload for POST /auth/register.
export interface RegisterIn {
  display_name?: unknown
  password: unknown
  username: unknown
}

// 说明里的一行:``recorded`` 假 = 快照里没有这个键(旧行),前端写
// 「未记录」,不拿现值补历史。
export interface ReplayLineOut {
  key: unknown
  label: unknown
  recorded?: boolean
  value: unknown
}

// ``GET /executions/{id}/rerun-preview``:会沿用 / 会重新解析 / 不带过去。
// ``mode`` = replay(按配方回放)/ integration(按订阅当前确认值)/
// unsupported(Suite 编排与临时调用:只给指路,``suiteId`` / ``link`` 指向
// 要重新运行的 Suite)。
export interface RerunPreviewOut {
  dropped?: Array<ReplayLineOut>
  link?: unknown | null
  mode: unknown
  note?: unknown | null
  replayed?: Array<ReplayLineOut>
  resolved?: Array<ReplayLineOut>
  suiteId?: number | null
}

// B1 路径推断入参 — 透传 plate resolve-paths action 的 body。
export interface ResolvePathsRequest {
  path_prefix?: unknown | null
  response_body_sample: unknown
}

export interface RestoredEntity {
  entityId: unknown
  entityType: unknown
}

// 动线评审高#2:角色调整(降级/移除/停用)前的只读影响预览。
// 
// 事实来源与写路径同源:令牌 = ``principal_id ∧ kind=project ∧ 未吊销``
// (写侧 notify_holder_lost 同一集合);订阅 = ``holder_id ∧ state='idle'``
// (写侧 pause_subscriptions_of_deactivated 同一谓词,running 不列 ——
// 在飞由收口后下一拍认领闸兜底,写侧同口径)。效果语义在字段里
export interface RoleImpactOut {
  subscriptionEffect?: unknown
  subscriptions?: Array<number>
  tokenEffect?: unknown
  tokens?: Array<RoleImpactTokenOut>
  userId: number
}

export interface RoleImpactTokenOut {
  id: number
  kind: unknown
  name: unknown
}

export interface RollbackConflictItem {
  entityId: unknown
  entityType: unknown
  note: unknown
}

export interface RollbackReport {
  batchId: unknown
  conflicts?: Array<RollbackConflictItem>
  restored?: Array<RestoredEntity>
  status: unknown
}

// 这个项目类型下的一个行级功能开关。
export interface RowFeatureState {
  enabled: boolean
  feature: unknown
  objectType: unknown
}

export interface RunOptions {
  debug?: DebugSpec | null
  n_runs?: number
  parallel?: number
  step_from?: number | null
  step_to?: number | null
  subscribe?: Array<SubscribeRule> | null
}

// 一次执行的配方(recipe):数据集/认证等全是纯值。
// 
// Case 层已解散 — RunRequest 即配方本身,直接挂在 scenario 上。
// 旧 ``env`` 字段已随 D2 退役;``environmentId``(authz M2a S2.1)后随
// §8.2 环境降级轮退役 — 旧客户端多发的这两类键被 pydantic 静默忽略,
// 仅失效、不 422(重跑的环境回放走 dispatch 的 ``env_replay`` 参数,
export interface RunRequest {
  batchId?: unknown | null
  callbackPath?: unknown | null
  clientRef?: unknown | null
  credentialSource?: "personal" | "project" | null
  dataSetIds?: Array<unknown>
  dataSetSelection?: Array<DataSetSelection>
  execConfigContract?: unknown | null
  execConfigId?: number | null
  execConfigMode?: unknown | null
  expectedResourceVersion?: unknown | null
  expectedRevision?: number | null
  expectedScenarioRevision?: number | null
  expectedSchemeUid?: unknown | null
  graph?: GraphSpec | null
  injectionEntryIds?: Array<unknown>
  inputCredential?: unknown | null
  params?: Record<string, unknown> | null
  participantOverrides?: Array<ParticipantOverride> | null
  release?: Record<string, unknown> | null
  reportDefinitionId?: number | null
  runOptions?: RunOptions | null
  scenarioId?: unknown | null
  schemeId?: unknown | null
  schemeName?: unknown | null
  serviceBindings?: Record<string, ServiceBinding>
  steps?: Array<Record<string, unknown>> | null
}

export interface RunResponse {
  executionId: number
  identityMode?: unknown
  runId: unknown
}

// 场景级运行方案(工作台一等实体,plate 零感知,spec §4)。
// 
// /run-schemes CRUD(方案唯一读写面)的请求/响应 wire 契约;
// isDefault/options(M10 RunOptions)为工作台键。
export interface RunScheme {
  accountComboId?: number | null
  dataSetIds?: Array<unknown>
  dataSetSelection?: Array<DataSetSelection>
  execConfigId?: number | null
  expectedRevision?: number | null
  injectionEntryIds?: Array<unknown>
  isDefault?: boolean
  logSub?: unknown
  name: unknown
  options?: Record<string, unknown>
  serviceBindings?: Record<string, ServiceBinding>
}

// 方案读面响应模型(0071:从通用 object 改为带字段;payload
// 投影的 options 形状随行,extra 放行)。schemeUid 是身份比较的
// 唯一键(§11.5)。
export interface RunSchemeOut {
  accountComboId?: number | null
  compatKind: "new" | "compat"
  compatReasons?: Array<"pin" | "combo" | "bindings" | "blocked">
  execConfigId?: number | null
  isDefault: boolean
  name: unknown
  repairReason?: unknown | null
  repairStatus: unknown
  revision: number
  schemeId: unknown
  schemeUid: unknown
}

// RS4a 保存检查入参（§5.6）。
export interface SaveCheckIn {
  scenarioId: unknown
  system?: unknown | null
  targetRevision: unknown
}

// Read shape for a Scenario (list / detail / create response).
export interface Scenario {
  capabilities?: ScenarioCapabilities | null
  config?: Record<string, unknown> | null
  dataSetCount?: number
  hasPublicCopy?: boolean | null
  meta: ScenarioMeta
  newAuths?: Array<unknown> | null
  orchestration?: Orchestration | null
  projectId?: number | null
  resource?: Record<string, unknown> | null
  schemeCount?: number
  starred?: boolean
  stepCount?: number
  steps?: Array<Record<string, unknown>>
  tags?: Array<unknown>
  visibility?: unknown
}

// 行级能力位(DP-08 一期;services/row_caps 单源求值):类型开关
// (§7 L3)∧ 表 B 授权谓词 ∧ 行状态。True = 对应入口对当前主体开放,
// 端点仍各自把关;False 的格前端隐藏入口。``copy`` 只说源侧(这一行能不能
// 复制走),目标项目由目标侧的创建门另判。
export interface ScenarioCapabilities {
  copy: boolean
  delete: boolean
  edit: boolean
  export: boolean
  exportByScheme: boolean
  promote: boolean
  publish: boolean
  run: boolean
  schemes: boolean
  share: boolean
  transfer: boolean
  unpublish: boolean
}

// Platform draft container.
// 
// definition: the plate Scenario structure as a free-form dict. Backend does
//             not model plate's internal types — plate /convert is the single
//             validation authority ("plate outputs a neutral dict; consumers
//             model it themselves").
export interface ScenarioDraft_Input {
  assertion_registry?: Record<string, unknown>
  authDrafts?: Array<AuthDraftIn> | null
  definition: Record<string, unknown>
  orchestration?: Orchestration
  paramSlots?: Array<ParamSlot>
  paramsStrict?: boolean
  ui?: Record<string, unknown>
}

// Platform draft container.
// 
// definition: the plate Scenario structure as a free-form dict. Backend does
//             not model plate's internal types — plate /convert is the single
//             validation authority ("plate outputs a neutral dict; consumers
//             model it themselves").
export interface ScenarioDraft_Output {
  assertion_registry?: Record<string, unknown>
  definition: Record<string, unknown>
  orchestration?: Orchestration
  paramSlots?: Array<ParamSlot>
  paramsStrict?: boolean
  ui?: Record<string, unknown>
}

// 列表行形态 — 响应投影:不含 steps/config/resource/orchestration
// (payload 重的字段),列表页只消费 meta 摘要 + 计数 + starred。
// 
// 服务端查询仍是全表加载 payload + Python 过滤(M1 不假装拿到 SQL 端
// 过滤——那是 M3 生成列上线后的事);本形态砍的是**响应体**,不是查询。
export interface ScenarioListItem {
  capabilities?: ScenarioCapabilities | null
  dataSetCount?: number
  hasPublicCopy?: boolean | null
  meta: ScenarioMeta
  projectId?: number | null
  schemeCount?: number
  starred?: boolean
  stepCount?: number
  tags?: Array<unknown>
  varCount?: number
  visibility?: unknown
}

// Page 信封(§4.1 统一列表契约):{items, total, page, pageSize}。
export interface ScenarioListOut {
  items: Array<ScenarioListItem>
  page: number
  pageSize: number
  total: number
}

// Scenario metadata; one Scenario has exactly one Meta.
// 
// M2 ``Meta`` 的**超集读投影**:声明的字段做校验与别名,其余字段
// (``requirementRef`` 及 M2 后续新增)经 ``extra="allow"`` 原样透传。
// 读侧由 ``_meta_from_row`` 从 payload.definition.meta 组装 —— 此前
// 手写字段清单对未知键静默丢弃,requirementRef 读侧被剥、编排器水合
export interface ScenarioMeta {
  author?: unknown
  createTime?: unknown | null
  description?: unknown
  expire?: boolean
  module?: unknown
  name: unknown
  owner?: unknown
  plate?: Record<string, unknown> | null
  priority: number
  scenarioId: unknown
  system?: Array<unknown>
  tags?: Array<unknown>
  updateTime?: unknown | null
  version?: unknown
}

// ``?fields=options`` 轻量元数据形态(§4.2)——选择器与名称映射专用,
// 砍掉四处「为拿名字拉全量场景表」。可见性口径与列表一致(member =
// 自己 + public / admin = 全量,由路由层保证)。
export interface ScenarioOptionsItem {
  name: unknown
  owner?: unknown
  projectId?: number | null
  scenarioId: unknown
  visibility?: unknown
}

// options 形态共用同一 Page 信封(§4.1)。
export interface ScenarioOptionsOut {
  items: Array<ScenarioOptionsItem>
  page: number
  pageSize: number
  total: number
}

// 反查面板 · 单条场景引用:kinds ⊆ {template, snapshot}。
// 
// owner_id 供前端算「删除会被拦截」的预告(与 DELETE 409 同口径:
// 本人场景的 template 才阻断,schemas 见 auth_references)。
export interface ScenarioRefItem {
  kinds: Array<unknown>
  name: unknown
  ownerId: number
  scenarioId: unknown
}

export interface ScenarioRefsOut {
  hidden_count?: number
  visible?: Array<ScenarioRefItem>
}

// 与派发记录同口径，空选择含一条隐式基线，n_runs 在单行内执行。
export interface SchemeBatchFacts {
  credentialSource: "personal" | "project"
  injectionCount: number
  rowCount: number
  totalRuns: number
}

// 新编辑命令的请求体(改造计划 S10):必带实体 + 修订;开放字段四选若干
// (没给的不动)。绑定三字段与别的字段先收下来(``extra="allow"``),由
// ``scheme_store.check_edit_fields`` 422 点名 —— 绑定只能经旧整稿 PUT /
// 修复命令改,不走这条命令。只认 wire 名(camelCase)。
export interface SchemeEditIn {
  dataSetSelection?: Array<DataSetSelection> | null
  expectedRevision: number
  expectedSchemeUid: unknown
  injectionEntryIds?: Array<unknown> | null
  name?: unknown | null
  options?: Record<string, unknown> | null
}

export interface ScopeIn {
  aliases?: Array<unknown>
  authIds?: Array<number>
}

// 服务键 → 别名(authz M2a S6,consolidated §4.1「方案只做选择,
// 不存值」):``{"alias": "fin-maker"}`` = 服务键 ``fin`` 用别名
// ``fin-maker`` —— 条目默认与 carry 别名键随之切换;地址只由环境
// 决定(同基础服务校验在 ``service_aliases.validate_binding_aliases``)。
// 
// ``url`` / ``authAlias`` 已退役 → 422 ``binding_field_retired``;
export interface ServiceBinding {
  alias: unknown
}

export interface ServiceBindingsOut {
  bindings?: Record<string, CarryEntryValueOut | CarryEntryRemovedOut>
  scope?: unknown | null
  scopeId?: number | null
}

export interface ServiceCreate {
  abbr?: unknown
  description?: unknown
  kind?: "plate" | "external" | "integration"
  name: unknown
  system?: unknown
}

export interface ServiceDrift {
  baseService?: unknown | null
  instanceEnvId?: number | null
  orphaned?: Array<unknown>
  renamedSuggestions?: Array<Record<string, unknown>>
  service: unknown
  uncovered?: Array<unknown>
}

export interface ServiceFieldsOut {
  degraded?: boolean
  fields?: Array<CarryFieldFace>
}

export interface ServiceGrid {
  endpoints?: Array<GridEndpoint>
  plateReachable: boolean
  service: unknown
  stats?: GridStats
}

// 服务×环境实例(组合 deployments + system_env_instances + identities)。
export interface ServiceInstanceOut {
  baseUrl?: unknown
  envId: number
  envName?: unknown
  groupId?: unknown
  identities?: Array<InstanceIdentityOut>
  line?: unknown
  loginUrl?: unknown
  note?: unknown
  tags?: Array<unknown>
}

export interface ServiceInstanceOverviewOut {
  services?: Array<ServiceWithInstancesOut>
}

// 创建/编辑一个服务×环境实例。
// 
// * ``envId`` / ``envTag`` 二选一(自由标签不存在时自动登记);
// * ``baseUrl`` 写 deployments(API 地址);
// * ``loginUrl``/``line``/``note`` 写 system_env_instances(登录口按
//   系统×环境共享);
export interface ServiceInstancePut {
  baseUrl?: unknown | null
  envId?: number | null
  envTag?: unknown | null
  identity?: InstanceIdentityIn | null
  line?: unknown | null
  loginUrl?: unknown | null
  note?: unknown | null
}

// W11 三态分类读面(编排器徽标/保存告警数据源;kind 自主档)。
export interface ServiceKindsOut {
  external?: Array<unknown>
  plate?: Array<unknown>
  unknown?: Array<unknown>
}

export interface ServiceListOut {
  plateReachable?: boolean
  services?: Array<ServiceOut>
  unregistered?: Array<unknown>
}

export interface ServiceOut {
  abbr?: unknown
  createdAt?: unknown | null
  description?: unknown
  inCatalog?: boolean
  kind?: "plate" | "external" | "integration"
  name: unknown
  system: unknown
  updatedAt?: unknown | null
}

export interface ServicePatch {
  abbr?: unknown | null
  description?: unknown | null
  system?: unknown | null
}

export interface ServiceWithInstancesOut {
  instances?: Array<ServiceInstanceOut>
  kind?: "plate" | "external" | "integration"
  name: unknown
  system: unknown
}

// 副本模式结果:新资源 id(场景)或 suiteId + 成员映射摘要。
export interface ShareCopyOut {
  memberCount?: number
  mode: unknown
  scenarioId?: unknown | null
  suiteId?: number | null
  suiteName?: unknown | null
}

export interface ShareCreateIn {
  granteeUserId: number
  mode?: unknown
  resourceId: unknown
  resourceType: "scenario" | "suite"
}

export interface SnapshotRef {
  entityId: unknown
  entityType: unknown
}

export interface StarIn {
  starred: boolean
}

// Platform-side fields for one step, index-aligned with definition.steps[i].
export interface StepOrchestration {
  enabled?: boolean
  name?: unknown
}

// RS4a 提交入参（§5.7）。
export interface SubmitIn {
  applyToSimilar?: boolean
  ops?: Array<Record<string, unknown>>
  reviewConfirmed?: boolean
  saveMode: unknown
  scenarioId: unknown
  system?: unknown | null
  targetRevision: unknown
}

// 确认提交(0071):单次提交确认 DTO 与 ``expectedFingerprint``
// —— 服务端按 DTO 重算指纹,失配 409(摘要之后内容又变,不得沿用
// 旧摘要确认;并发修改 state_mapping 同律)。
export interface SubscribeIn {
  confirmation: SubscriptionConfirmation
  expectedFingerprint: unknown
}

export interface SubscribeRule {
  events?: Array<unknown> | null
  logs?: LogSelector | null
  sink: unknown
  where?: Record<string, unknown>
}

// 统一确认 DTO(D7,计划 1A+1B):七项确认输入。映射键序由服务端
// canonical JSON 兜底(「映射按规范排序」)。schemeChoice 为 default、
// explicit(带 schemeId)或 raw;schemeId 只用于请求寻址 —— 服务端
// 在确认时解析出方案行并固化不可变 scheme_uid(default 必须解析到
// 唯一合法默认,raw 无 UID;冻结设计「无唯一合法默认时禁止选第一条」)。
export interface SubscriptionConfirmation {
  credentialSource?: "personal" | "project" | null
  execConfigId?: number | null
  outputMapping?: Record<string, unknown>
  resultPolicy?: unknown
  schemeChoice?: "default" | "explicit" | "raw"
  schemeId?: unknown | null
  stateMapping?: Record<string, unknown>
  targetSystem?: unknown
  triggerCron: unknown
}

// 套件行级能力位(DP-08 一期;services/row_caps 单源求值):类型开关
// (§7 L3)∧ 表 B 授权谓词 ∧ 行状态。True = 入口对当前主体开放,端点仍
// 各自把关;False 的格前端隐藏入口。``copy`` 只说源侧,目标项目由目标侧
// 的创建门另判。
export interface SuiteCapabilities {
  copy: boolean
  delete: boolean
  edit: boolean
  promote: boolean
  publish: boolean
  run: boolean
  share: boolean
  transfer: boolean
  unpublish: boolean
}

// 整体保存(重构方案 PUT /suites/{id}/composition):模式、成员
// 及顺序、编排配置一次落库;rev 乐观锁,冲突 409 附最新内容。
export interface SuiteCompositionIn {
  members: Array<CompositionMemberIn>
  mode?: "aggregate" | "chain" | "fanout" | "compose"
  modeConfig?: Record<string, unknown>
  rev: number
}

// name 可省略:服务端生成不重名的草稿名(「未命名 Suite N」,
// 重构方案:画布首次拖入创建草稿);带 name 的创建不是草稿。
// UPC M4 切片 12(D6):全局 POST = 缺省归属面(创建者默认私有空间);
// ``projectId`` 字段随项目路径退役 —— 请求体再带一律 422 指路
// (不静默忽略,ProjectPatchIn._reject_default_env 同款)。
export interface SuiteCreateIn {
  description?: unknown
  name?: unknown | null
}

export interface SuiteDetailOut {
  capabilities?: SuiteCapabilities | null
  createdAt?: unknown | null
  description: unknown
  hasPublicCopy?: boolean | null
  isDraft?: boolean
  memberCount: number
  members: Array<SuiteMemberOut>
  mode: unknown
  modeConfig?: Record<string, unknown> | null
  name: unknown
  rev?: number
  suiteId: number
  updatedAt?: unknown | null
  visibility: unknown
}

// 复制目标:缺省 = 接收人的默认私有空间。
export interface SuiteForkIn {
  targetProjectId?: number | null
}

// 场景反查所属 suite(GET /api/scenarios/{id}/suites)。
export interface SuiteLookupItem {
  memberCount: number
  name: unknown
  ownerName?: unknown
  suiteId: number
}

export interface SuiteMemberOut {
  addedAt?: unknown | null
  module: unknown
  name: unknown
  role?: "main" | "before" | "after"
  scenarioId: unknown
  sort: number
  visibility: unknown
}

export interface SuiteMembersAddIn {
  scenarioIds: Array<unknown>
}

// 整表排序:按列表顺序重编 sort(0..n-1)。
export interface SuiteMembersOrderIn {
  scenarioIds: Array<unknown>
}

export interface SuitePageOut {
  items: Array<SuiteSummaryOut>
  page: number
  pageSize: number
  total: number
}

export interface SuitePatchIn {
  clearDraft?: boolean
  description?: unknown | null
  name?: unknown | null
}

// Suite 整体适配入参（§5.8）。
export interface SuiteSubmitIn {
  saveMode: unknown
  suiteId: number
  system?: unknown | null
  targetRevision: unknown
}

export interface SuiteSummaryOut {
  capabilities?: SuiteCapabilities | null
  createdAt?: unknown | null
  description: unknown
  hasPublicCopy?: boolean | null
  isDraft?: boolean
  latestRun?: Record<string, unknown> | null
  memberCount: number
  mode: unknown
  name: unknown
  ownerName?: unknown | null
  publishedMembers?: Array<unknown> | null
  rev?: number
  suiteId: number
  updatedAt?: unknown | null
  visibility: unknown
}

// 按系统的子配置(§4:多系统混合编排下每组配置的组成单元)。
export interface SystemSubConfig {
  aliases?: Array<unknown>
  bindings?: Record<string, unknown>
  carryOverrides?: Record<string, _CarryEntryValue | _CarryEntryRemoved | unknown | null>
  carryRemovals?: Array<unknown>
  comboRef?: number | null
  mode?: "direct" | "reference"
  overrides?: Record<string, unknown>
  participants?: Record<string, unknown>
  service: unknown
}

export interface TaskIn {
  callbackPath?: unknown | null
  cardTemplate?: unknown
  clientRef?: unknown | null
  identityMode?: unknown
  name: unknown
  projectId?: number | null
  resultPolicy?: unknown
  scenarioId: unknown
  schemeId?: unknown | null
  targetSystem?: unknown
  triggerCron?: unknown
  visibility?: unknown
}

export interface TaskPatch {
  callbackPath?: unknown | null
  clientRef?: unknown | null
  name?: unknown | null
  resultPolicy?: unknown | null
  schemeId?: unknown | null
  targetSystem?: unknown | null
  tokenId?: number | null
  triggerCron?: unknown | null
  visibility?: unknown | null
}

export interface TestResult {
  message: unknown
  ok: boolean
  status_code?: number | null
}

// 令牌概要:名称、状态、提示码 —— 提示码以外没有任何标识符。
export interface TokenBrief {
  createdAt: unknown
  expiresAt: unknown
  hint: unknown
  id: number
  kind: unknown
  lastUsedAt?: unknown | null
  name: unknown
  status: unknown
}

export interface TokenCreateIn {
  callbackUrl?: unknown | null
  kind?: unknown
  name: unknown
  scope?: ScopeIn
  ttlDays?: number
}

// Auth response shape — access + refresh + bearer marker + user.
export interface TokenOut {
  access_token: unknown
  refresh_token: unknown
  token_type?: unknown
  user: UserPublic
}

export interface TokenRenewIn {
  ttlDays: number
}

export interface TransferIn {
  toUserId: number
}

// C10 未索引步骤(缺 endpoint_id)—— 适配保护缺口警示条数据。
export interface UnindexedStepOut {
  reason: unknown
  scenarioId: unknown
  stepIndex: number
}

export interface UnreadCountOut {
  count: number
  roleVersion?: unknown | null
}

// 平台用户行的能力位(缺位一律只读:旧后端 / /auth/me 不带)。
// 
// * ``editProfile`` / ``resetPassword``:持 ``users.manage`` 对任何一行,或本人
//   对自己那一行(自助);
// * ``setRole``:持 ``users.manage``,且这一行还有别的角色可落(末位在职超管
//   只能保持「超级管理员」);可选的角色另见 ``grantableRoles``;
export interface UserCapabilities {
  activate: boolean
  deactivate: boolean
  delete: boolean
  editProfile: boolean
  resetPassword: boolean
  setRole: boolean
}

// Payload for POST /users(admin 开号,M2.5 收紧:任何登录用户都能
// 自行开号的 spec-1 遗留已闭合 —— 用户管理页是唯一开号入口)。
export interface UserCreateIn {
  display_name?: unknown
  password: unknown
  role?: "user" | "admin" | "super_admin"
  username: unknown
}

// DELETE /users/{id} 处置入参(P2-2 三选一,默认转公共库)。
// 
// * ``publicize``:私有场景转公共库(署名保留原作者字符串快照);
// * ``transfer``:场景转让给 ``transfer_to`` 指定成员(数据集/方案
//   随场景走;个人别名一并转共享);
// * ``purge``:场景一并删除(前端明示二次确认)。
export interface UserDeleteIn {
  disposal?: "publicize" | "transfer" | "purge"
  public_transfer_to?: number | null
  transfer_to?: number | null
}

// Page 信封(§6.3):用户列表分页(接口收紧已随 M2.5 落地)。
export interface UserListOut {
  items: Array<UserOut>
  page?: number
  pageSize?: number
  total?: number
}

// 用户管理面的一行。
export interface UserOut {
  blockedReason?: unknown | null
  capabilities?: UserCapabilities | null
  created_at: unknown | null
  display_name: unknown
  grantableRoles?: Array<"user" | "admin" | "super_admin"> | null
  id: number
  is_active: boolean
  is_system?: boolean
  role?: "user" | "admin" | "super_admin"
  updated_at?: unknown | null
  username: unknown
}

// Payload for PATCH /users/{user_id}.  All fields optional.
// 
// ``role``(M2.5)取代 is_admin 成为人事权威字段;末位 admin 保护
// 按角色判定(不可降级最后一个 admin)。
export interface UserPatchIn {
  display_name?: unknown | null
  is_active?: boolean | null
  new_password?: unknown | null
  role?: "user" | "admin" | "super_admin" | null
}

// 用户授权画像。``privateSpaceCount`` 只给计数:私有空间的名称与内容
// 不出现。``trail`` 是落到这个人身上的授权变更流水,最新在前;每行只带
// 这个页面允许展示的字段 —— ``detail`` 按动作走白名单,私有空间上的写
// 不给名称与内容(对象列的资源类型是 ``private_space``,见
// ``authz/profile_trail``)。
export interface UserProfileOut {
  capabilities: Array<unknown>
  createdAt: unknown
  displayName?: unknown | null
  id: number
  isActive: boolean
  memberships: Array<Membership>
  pendingTokens: Array<ProjectTokenBrief>
  personalTokens: Array<TokenBrief>
  privateSpaceCount: number
  projectTokens: Array<ProjectTokenBrief>
  role: unknown
  trail: Array<AuditLogOut>
  trailTotal: number
  username: unknown
}

// Public-facing user view. ``created_at`` is serialized to ISO 8601 string.
export interface UserPublic {
  created_at: unknown | null
  display_name: unknown
  id: number
  is_active: boolean
  is_system?: boolean
  role?: "user" | "admin" | "super_admin"
  updated_at?: unknown | null
  username: unknown
}

export interface ValidationError {
  ctx?: Record<string, unknown>
  input?: unknown
  loc: Array<unknown | number>
  msg: unknown
  type: unknown
}

export interface VisitIn {
  kind: "scenario" | "suite" | "project" | "execution" | "integration_task"
  objectId: unknown
}

// 墓碑:``{"removed": true}``(计划切片 5 请求形状表)。
export interface _CarryEntryRemoved {
  removed: boolean
}

// 值行:``{"value": <JSON>}``(removed 显式 false 或缺省)。
export interface _CarryEntryValue {
  removed?: boolean
  value: unknown
}

export interface _SuiteRunIn {
  credentialSource?: "personal" | "project" | null
  only?: Array<unknown>
  participantOverrides?: Record<string, Array<ParticipantOverride>> | null
  toNode?: unknown | null
}

// 校验的请求体(此前只收查询参数 ``credentialSource``,没有请求体;第五步
// 5-3 起多一个可选的请求体,不带照旧):``participantOverrides`` 与发起是
// 同一个字段、同一份键的约定 —— 校验认了它,结论才是带着这份调整发起会
// 得到的那个;回包的 ``units`` 列出逐单元的生效明细。
export interface _SuiteValidateIn {
  only?: Array<unknown>
  participantOverrides?: Record<string, Array<ParticipantOverride>> | null
  rerunExecutionId?: number | null
  toNode?: unknown | null
}

export interface app__routers__project_join_requests__ApproveIn {
  role?: "admin" | "member" | "user" | null
}

export interface app__routers__project_join_requests__RejectIn {
  reason?: unknown
}

export interface app__routers__project_promotions__ApproveIn {
  decisions?: Array<DecisionIn>
}

export interface app__routers__project_promotions__RejectIn {
  reason: unknown
}
