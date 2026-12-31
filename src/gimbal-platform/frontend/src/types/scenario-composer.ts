import type { FieldState } from './plate'
/**
 * types/scenario-composer.ts — 场景编排的平台容器类型
 *
 * 编排结构统一为容器对象(用户拍板):
 * - definition: plate 完整结构(ScenarioView),描述"变化的被测系统",原样透传 plate /convert
 * - orchestration: 平台渲染/编排辅助字段,与 definition 易分离
 *
 * Plate 是结构权威源;平台不重新描述被测系统,只附加展示/编排元数据。
 * plate 改字段(只要渲染字段还在)前端渲染逻辑不变即可扩展。
 *
 * plate 对外契约类型(ScenarioView/StepView/IOFieldBinding 等)在 @/types/plate。
 */
import type { ScenarioView } from '@/types/plate'
import type { AssertionRegistry } from '@/types/assertion-registry'

// ─── 系统 / 模块 ──────────────────────────────────────────────────
export type SystemTag = 'fin' | 'logi' | 'wms' | 'mall' | 'common' | string

// ─── 平台编排辅助(与 definition.steps index 对齐)──────────────────
export interface StepOrchestration {
  /** 步骤启用开关(平台编排态;plate Step 无此字段) */
  enabled: boolean
  /** 平台展示名(plate Step 只有 description) */
  name: string
}

export interface Orchestration {
  /** 与 definition.steps 严格同序同长,index 对齐 */
  steps: StepOrchestration[]
  /** resource 的说明文字(plate Resource 基类只有 name),按 name 对齐 */
  resourceMeta: Record<string, string>
}

// ─── 平台草稿容器 ──────────────────────────────────────────────────
/** 调用身份草稿(保存期通道;架构一致性收窄):
 *  只建 username-ref 身份条目,不创建账户、不碰密码 —— 凭证由
 *  `POST /auths` 即时写入池;Admin 走服务注册,非 Admin 随场景保存
 *  同事务建条目。`baseService` = 用户选中的服务实例锚(不再是 system)。 */
export interface AuthDraftView {
  /** 条目名(= 场景引用名;全局唯一,重名 409 auth_draft_alias_taken) */
  name: string
  /** 服务锚(须已在主档登记;未知服务 422 auth_draft_service_unknown) */
  baseService: string
  /** 环境标签 id(身份条目的执行标签) */
  envId: number
  username: string
  /** 展示名/角色(可选) */
  display?: string
}

export interface ScenarioDraft {
  /** plate 完整结构,核心属性,原样透传 plate /convert */
  definition: ScenarioView
  /** 平台渲染/编排辅助字段,易分离,不发给 plate */
  orchestration: Orchestration
  /** 断言管理注册表(spec v2 §3);缺省 = 空(旧场景/旧客户端) */
  assertion_registry?: AssertionRegistry
  /** M4/Q18:编辑器状态(定义之外)—— fieldStates 按步骤位置索引 */
  ui?: { fieldStates?: Record<string, Record<string, FieldState>> }
  /** 调用身份草稿(保存期通道,仅 username-ref;见 AuthDraftView) */
  authDrafts?: AuthDraftView[]
}

// ─── 读侧(列表/详情,非草稿)──────────────────────────────────────
// 读侧 step 直接透传 plate 的 step dict,不做表单化建模。
export interface Scenario {
  meta: {
    scenarioId: string
    name: string
    description: string
    module: string
    priority: number
    author: string
    owner: string
    tags: string[]
    system: SystemTag[]
    version?: string
    expire?: boolean
    createTime?: string
    /** 最后编辑时间（编排态透传；“最后编辑”列已在使用） */
    updateTime?: string
    /** 版本声明(Release 4.4):{系统: '<line>#<n>' | 'working'}。
     *  读侧透传 —— 编排器水合必须原样保留(丢它 = 锚点步骤的 call
     *  在 /convert 直通校验必炸,保存还会把无声明损坏写回库)。 */
    plate?: Record<string, string>
  }
  /** plate step dicts (读侧透传) */
  steps: Record<string, unknown>[]
  /** 读侧可能附带 plate 的 config/resource(透传,非表单化) */
  config?: Record<string, unknown>
  resource?: Record<string, unknown>
  /** 平台编排态(平台渲染字段),round-trip 用于 composer reload;缺省时前端回退默认 */
  orchestration?: Orchestration
  dataSetCount: number
  stepCount: number
  /** 运行方案数(读侧聚合,wire camelCase 透传;缺省 = 旧缓存过渡,入口不显示数字) */
  schemeCount?: number
  /** 兼容镜像:后端恒等于 meta.tags(scenario_store 序列化时逐字拷贝)。
   *  真源是 meta.tags,新代码请读 meta.tags;此字段仅服务既有列表/过滤消费方。 */
  tags: string[]
  starred?: boolean
  /** P1 读侧收紧:'private' 仅 owner/admin 可读;'public' 全员可读 */
  visibility?: 'private' | 'public'
  /** S7.1:所属项目 id(检索双源用它圈项目池;null = 私有) */
  projectId?: number | null
  /** 保存响应回带(阶段 2 §3.3):本次同事务新建的凭证/条目名清单;
   *  列表/详情读面恒 null。 */
  newAuths?: string[] | null
  /** 行级能力位(DP-08 一期):详情 / 保存 / 新建 / 复制回包恒带 —— 以回包
   *  替换详情对象时能力位不被覆盖成空;系统管道调用为 null。 */
  capabilities?: ScenarioCapabilities | null
  hasPublicCopy?: boolean | null
}

/** 行级能力位:类型开关 ∧ 表 B 授权谓词 ∧ 行状态,后端单源求值下发
 *  (services/row_caps)。前端只消费、不自行拼 kind / visibility / projectId
 *  判定;资源态禁用(套件空成员 / 草稿)由行字段另判,不进这里。
 *  ``copy`` 只说源侧(这一行能不能复制走);复制到哪个项目由目标项目的
 *  创建门另判(表 C 的 content.create)。 */
export interface ScenarioCapabilities {
  edit: boolean
  schemes: boolean
  run: boolean
  export: boolean
  exportByScheme: boolean
  copy: boolean
  share: boolean
  promote: boolean
  publish: boolean
  unpublish: boolean
  transfer: boolean
  delete: boolean
}

// ─── M1 列表响应投影(PG迁移方案 §7 M1 / §4.1)──────────────────────
/** 列表行形态:不含 steps/config/resource/orchestration(详情页专用)。 */
export interface ScenarioListItem {
  meta: Scenario['meta']
  dataSetCount: number
  schemeCount: number
  stepCount: number
  /** 声明变量数(列表「变量」列;count only,config 本体不出列表)*/
  varCount: number
  tags: string[]
  starred: boolean
  visibility: 'private' | 'public'
  /** S7.1:所属项目 id(项目徽标;null = 私有) */
  projectId?: number | null
  /** 行级能力位:项目镜头列表恒带;全局聚合列表为 null(不在聚合面渲染行菜单) */
  capabilities?: ScenarioCapabilities | null
  hasPublicCopy?: boolean | null
}

/** Page 信封(§4.1 统一列表契约):全部列表端点的统一返回形状。 */
export interface ScenarioPage {
  items: ScenarioListItem[]
  total: number
  page: number
  pageSize: number
}

/** ``?fields=options`` 轻量形态:选择器/名称映射专用(§4.2)。 */
export interface ScenarioOptionsItem {
  scenarioId: string
  name: string
  visibility: 'private' | 'public'
  owner: string
  /** 所属项目(改造计划 S15):执行器入队时按它取那个项目的新入口开放状态;
   *  旧后端没有这个字段 */
  projectId?: number | null
}

export interface ScenarioOptionsPage {
  items: ScenarioOptionsItem[]
  total: number
  page: number
  pageSize: number
}

// ─── 数据集(Case 层已解散,数据集直接挂场景;执行环境键不再写入,ADR-0003 #13)──
export interface DataSetRow { [field: string]: string | number | boolean }

export interface DataSet {
  datasetId: string
  scenarioId: string
  name: string
  description?: string
  rowCount: number
  rows: DataSetRow[]
  /** 变量锁本地放开清单(var-lock spec §3.2)— 数据集级元数据,
   *  与场景级 config.var_locks 互不影响;wire 键 camelCase,与 datasetId/rowCount 同 */
  varUnlocks?: string[]
}

export interface DataSetSummary {
  datasetId: string
  scenarioId: string
  name: string
  /** list 端不带;编辑页如需展示从 getDataSet 全量取 */
  description?: string
  rowCount: number
  preview: DataSetRow[]
}

export interface DataSetDraft {
  name: string
  description?: string
  rows: DataSetRow[]
  /** 变量锁本地放开清单(var-lock spec §3.2)— 数据集级元数据,
   *  与场景级 config.var_locks 互不影响;wire 键 camelCase,与 datasetId/rowCount 同 */
  varUnlocks?: string[]
}
