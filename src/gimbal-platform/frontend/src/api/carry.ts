/**
 * api/carry.ts —— carry 值层 client(spec §3.2;计划切片 5 union 化)。
 *
 * 契约对齐后端 app/routers/carry.py + app/schemas/carry.py:
 * - 值表两层:服务绑定(覆盖)→ 全局默认;条目 = {"value"} | {"removed"}
 *   严格 union(裸值/双成员 422)—— {"value": null} = 显式 JSON null,
 *   {"removed": true} = 墓碑(删除此坐标);键缺席 = 未配置。
 * - 写键:JSON Pointer(/a/b,~0/~1)或点分(存量形态);指针段内
 *   字面点 /a.b 422;新建坐标 PUT 回 201,纯替换 200。
 * - 读值表 CurrentUser(编排器提示,T14);写值表与 fields/drift 走
 *   AdminUser(配置页 T15 / 漂移面板 T16)。
 * - getDrift 返回完整 DriftReport:plate 不可达(plateReachable=False)时
 *   services 照常返回,但面视为空集 → 全部绑定误报为 orphaned —
 *   消费方必须先判 plateReachable 再渲染清单/放行批生成,
 *   防把不可达误读成漂移。
 *
 * http 是裸 axios 实例(响应拦截器透传 AxiosResponse),惯例同
 * api/adaptations.ts:解构 `.data`,baseURL 已含 /api,路径不带前缀。
 */
import http from '@/api/http'
import { getPublicProjectId } from '@/api/projects'

/** 计划切片 5(0074):值表条目 = {"value": <JSON>} | {"removed": true}
 *  严格 union;值行 value=null = 显式 JSON null,墓碑 = 删除此坐标
 *  (更粗层不再透出,细粒度层仍可重新定义)。 */
export type CarryJson =
  | string
  | number
  | boolean
  | null
  | CarryJson[]
  | { [k: string]: CarryJson }

export type CarryEntry = { value: CarryJson; removed?: false } | { removed: true }

/** 值表条目映射(path → 条目);键 = 值表存储键($. 面形点分)。 */
export type CarryValues = Record<string, CarryEntry>

/** 值行取值:墓碑 → undefined(坐标已删除);值行 → JSON 值(null=显式空)。 */
export function entryValue(e: CarryEntry | undefined): CarryJson | undefined {
  if (!e || ('removed' in e && e.removed)) return undefined
  return e.value
}

/** 展示编码:对象/数组 JSON 文本,其余 String(null → '')。 */
export function entryDisplay(e: CarryEntry | undefined): string {
  const v = entryValue(e)
  if (v === undefined) return ''
  if (v === null) return ''
  if (typeof v === 'string') return v
  return JSON.stringify(v)
}

/** authz M2a S4 作用域(UPC M4 切片 12 改路径寻址):'global'(公共项目
 * 层,Admin+ 写)/'project'(项目层,项目管理员 —— S7.3 项目配置页签)。
 * 'user' 个人层已随决策 8 收编为默认执行配置,不再寻址。 */
export type CarryScope = 'global' | 'project'

/** scope 附加参:project 层必须带 projectId。 */
export type ScopeTarget = { scope: CarryScope; projectId?: number }


/** 路径寻址(切片 12,D6:层寻址 = 项目路径,不留 ``?scope=`` 并行面):
 *  project → /projects/{projectId}/carry/*;global → 公共项目路径
 *  (公共项目 id 经 listProjects 进程内缓存解析)。 */
async function carryBase(target: ScopeTarget = { scope: 'global' }):
Promise<string> {
  if (target.scope === 'project') {
    if (target.projectId == null) {
      throw new Error('project 层 carry 须显式 projectId(路径寻址)')
    }
    return `/projects/${target.projectId}/carry`
  }
  return `/projects/${await getPublicProjectId()}/carry`
}

export async function getDefaults(
  target: ScopeTarget = { scope: 'global' },
): Promise<CarryValues> {
  const { data } = await http.get<{ defaults: CarryValues }>(
    `${await carryBase(target)}/defaults`)
  return data.defaults
}

export async function putDefaults(
  defaults: CarryValues, target: ScopeTarget = { scope: 'global' },
): Promise<CarryValues> {
  const { data } = await http.put<{ defaults: CarryValues }>(
    `${await carryBase(target)}/defaults`, { defaults })
  return data.defaults
}

/** 跨层并集读(跨项目聚合保留清单;编排器消费)。 */
export async function getBindings(): Promise<Record<string, CarryValues>> {
  const { data } = await http.get<{ bindings: Record<string, CarryValues> }>(
    '/carry/bindings')
  return data.bindings
}

/** 单层读(配置页编辑数据源;不带层寻址的并集读走 getBindings)。 */
export async function getBindingsFor(
  service: string, target?: ScopeTarget,
): Promise<CarryValues> {
  const { data } = await http.get<{ bindings: CarryValues }>(
    `${await carryBase(target)}/bindings/${encodeURIComponent(service)}`)
  return data.bindings
}

export async function putBindings(
  service: string, bindings: CarryValues, target?: ScopeTarget,
): Promise<CarryValues> {
  const { data } = await http.put<{ bindings: CarryValues }>(
    `${await carryBase(target)}/bindings/${encodeURIComponent(service)}`,
    { bindings })
  return data.bindings
}

/** §8.9 实例档读写:坐标 = (层, 系统名, 环境) —— 部署级默认值
 * (测试/预发布/生产同字段不同值),值对该系统全部服务在本环境生效。
 * 键序:条目 > 实例 > 服务 > 层默认;字段面复用 getServiceFields(系统名
 * 键面 = 成员服务声明并集)。系统须在主档、(system, env) 须有实例行
 * (否则 404);裸系统名值端点已 422 退役(carry_system_key_retired)。 */
export async function getBindingsForInstance(
  system: string, envId: number, target?: ScopeTarget,
): Promise<CarryValues> {
  const { data } = await http.get<{ bindings: CarryValues }>(
    `${await carryBase(target)}/bindings/${encodeURIComponent(system)}/instances/${envId}`)
  return data.bindings
}

export async function putBindingsInstance(
  system: string, envId: number, bindings: CarryValues, target?: ScopeTarget,
): Promise<CarryValues> {
  const { data } = await http.put<{ bindings: CarryValues }>(
    `${await carryBase(target)}/bindings/${encodeURIComponent(system)}/instances/${envId}`,
    { bindings })
  return data.bindings
}

/** 单个 carry 字段的面元信息(plate /full request.declarations 的 carry 通道条目聚合并集)。 */
export interface CarryEndpointMini {
  id: string
  name?: string
  method?: string
  path?: string
}

export interface CarryFieldFace {
  path: string
  type: string
  description: string
  /** G6:声明此字段的服务内端点集合(配置页分组上下文)。 */
  endpoints?: CarryEndpointMini[]
}

/** 字段面聚合响应(对齐后端 ServiceFieldsOut):degraded=True = 任一端点
 *  /full 失败(抛错或 404),面不完整 — 保存是整表替换,会不可逆删除
 *  不可见端点的绑定值,调用方必须据此禁存直到刷新恢复。 */
export interface ServiceFields {
  fields: CarryFieldFace[]
  degraded: boolean
}

export async function getServiceFields(
  service: string, target?: ScopeTarget,
): Promise<ServiceFields> {
  const { data } = await http.get<ServiceFields>(
    `${await carryBase(target)}/bindings/${encodeURIComponent(service)}/fields`)
  return data
}

/** 单服务漂移项:orphaned=绑定有面无 / uncovered=面有绑定无 /
 *  renamedSuggestions=单×单 配对建议(多候选不猜)。instanceEnvId 非空
 * (§8.9)= 实例键 (system, env) 的 diff 行(face = 系统成员服务并集,
 * 实例档暂不进适配批)。 */
export interface ServiceDrift {
  service: string
  instanceEnvId?: number | null
  orphaned: string[]
  uncovered: string[]
  renamedSuggestions: Array<{ from: string; to: string }>
}

/** 漂移报告:plateReachable=False 时 services 照常返回,但面视为空集 →
 *  全部绑定误报为 orphaned — 先判该信号再渲染/放行批生成。
 *  S7.6:scope/scopeId = 报告层标签(缺省请求 = 公共项目层)。 */
export interface DriftReport {
  services: ServiceDrift[]
  plateReachable: boolean
  scope?: string | null
  scopeId?: number | null
}

/** S7.6 按层拉漂移(路径寻址):target 缺省 = 公共项目层(Admin+ 写门);
 *  project 层 = 项目管理员(读门同写面 —— 漂移是维护视图)。 */
export async function getDrift(target?: ScopeTarget): Promise<DriftReport> {
  const { data } = await http.get<DriftReport>(
    `${await carryBase(target)}/drift`)
  return data
}
