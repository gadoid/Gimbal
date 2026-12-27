/**
 * auth_sessions.ts — typed wrappers around /api/auths/* endpoints.
 *
 * registry 重构(P1-8):凭证=账户实体(auth_accounts)。四元组
 * (owner|project, system, env, username) 唯一,密码一份 —— 改密一处、
 * 所有装载它的身份条目/场景同时生效。url/alias/slot 字段退役:
 * 登录地址在环境×系统实例(services/instances),装载在身份条目
 * (service-aliases,ref 引用账户)。username 不可改(实体键)。
 */
import http from './http'

export interface AuthSession {
  id: number
  /** 池来源(凭证治理 2c 双源检索):personal=本人池;project=项目池
   *  (检索面徽标;管理面 _member_view 掩码口径不变)。缺省 = personal
   *  (旧缓存/后端默认值)。 */
  source?: 'personal' | 'project'
  /** 系统名(与 Plate 侧一致;账户的 system 维度,跨服务共享登录) */
  system: string
  /** 账户归属环境(必填;无环境的执行无从解析身份) */
  envId: number
  username: string
  token_type: string
  expires_in: number
  created_at: string
  updated_at: string
  password_masked: string
  isDefault?: boolean
  /** 账号级字段(${slot.X.field} 消费) */
  accountFields?: Record<string, unknown>
  /** 回显:实例登录口(环境×系统唯一;缺席='') */
  loginUrl?: string
  /** 反查双计数:N 身份条目 / N 场景(模板∪方案绑定,快照不计) */
  identityRefCount?: number
  scenarioRefCount?: number
}

/** 反查面板(配套方案 §1.3):引用面,读时实时扫。 */
export interface IdentityRefItem {
  aliasName: string
  baseService: string
  envId: number
  refMode: string
  refUsername: string | null
  /** P02 批量换绑(v0.43):该条目自己的场景影响(可见名 + 不可见计数;
   *  同一道可见性裁决的条目名细分版,弹窗逐条展示用;旧宿主不消费。
   *  契约恒带,类型上可选 —— 旧回包/测试夹具不带也不报错) */
  scenarioRefs?: { visible: ScenarioRefItem[]; hidden_count: number }
}

/** kinds ⊆ {template, snapshot, scheme, config, service}(snake 契约对齐后端 auth
 *  schema)。scheme = 方案绑定选了这个条目;config = 执行配置的换用 / 参与者
 *  映射指到它;service = 步骤的服务键自己就是这个条目、没被绑定换名
 *  (2026-12-26 起;计数与删除拦截仍只认 template)。 */
export interface ScenarioRefItem {
  scenarioId: string
  name: string
  kinds: string[]
  /** 与 DELETE 409 同口径的拦截预告:本人场景的 template/scheme 才阻断。 */
  ownerId: number
}

export interface AuthReferences {
  identityRefs: IdentityRefItem[]
  scenarioRefs: { visible: ScenarioRefItem[]; hidden_count: number }
}

export interface AuthSessionCreateIn {
  system: string
  envId: number
  username: string
  password: string
  token_type?: string
  expires_in?: number
  accountFields?: Record<string, unknown>
  isDefault?: boolean
}

/** username/system/env 是账户实体键 —— 不可改;能改的只有密码与展示属性。 */
export interface AuthSessionPatchIn {
  password?: string
  token_type?: string
  expires_in?: number
  accountFields?: Record<string, unknown>
  isDefault?: boolean
}

export interface TestResult {
  ok: boolean
  status_code: number | null
  message: string
}

/** M4 Page 信封 + 全量类型计数(metaText 的服务端供给)。 */
export interface AuthsPage {
  items: AuthSession[]
  total: number
  page: number
  pageSize: number
  tokenTypeCounts: Record<string, number>
}

export function list(params?: {
  q?: string
  token_type?: string
  /** 双源检索(凭证治理 2c):personal(缺省,存量行为)/ project /
   *  all(本人池 ∪ project_id 池);project/all 须携 project_id。 */
  source?: 'personal' | 'project' | 'all'
  project_id?: number
  /** 环境标签精确过滤(执行标签同键域) */
  env_id?: number
  page?: number
  page_size?: number
}) {
  return http
    .get<AuthsPage>('/auths', { params })
    .then((r) => r.data)
}

/** 全量便利:按页取到 total 为止(单页上限 200)。此前只取第一页 —— 账户多于
 *  200 个时后半截静默丢失:换绑弹窗拿它当预演池,跨环境同名账户落在下一页
 *  就会被误判成唯一候选(2026-12-26 第二轮评审 P2-05)。任何一页失败整体
 *  失败,不交出半份清单。 */
export async function listAll(): Promise<AuthSession[]> {
  const PAGE = 200
  const out: AuthSession[] = []
  let total: number | null = null
  for (let page = 1; page <= 500; page += 1) {
    const p = await list({ page, page_size: PAGE })
    out.push(...p.items)
    const n = Number(p.total)
    if (Number.isFinite(n)) total = n
    // 最后一页装不满就到头了;total 不是有限数(旧回包)时也只认装没装满
    if (p.items.length < PAGE) break
    if (!Number.isFinite(n) || out.length >= n) break
  }
  // 清单完整性(2026-12-26 第三轮评审 P2-03):排序没有唯一兜底列时,分页边界
  // 上同一行会出现在两页、另一行两页都没有(库里实见)—— 带重复或缺行的清单
  // 当预演池会把多候选误判成唯一。有重复、或与声明的 total 对不上,整体失败
  // (调用面按「读取失败」处理,不拿残缺清单往下走)
  const ids = new Set(out.map((a) => a.id))
  if (ids.size !== out.length) {
    throw new Error(`账户清单不完整:分页间有重复(${out.length} 行、${ids.size} 个账户)`)
  }
  if (total !== null && ids.size !== total) {
    throw new Error(`账户清单不完整:应到 ${total} 个,取到 ${ids.size} 个`)
  }
  return out
}

export function create(payload: AuthSessionCreateIn) {
  return http.post<AuthSession>('/auths', payload).then((r) => r.data)
}

export function patch(id: number, payload: AuthSessionPatchIn) {
  return http.patch<AuthSession>(`/auths/${id}`, payload).then((r) => r.data)
}

export function remove(id: number) {
  return http.delete(`/auths/${id}`).then(() => undefined)
}

/** 置为该 system 的默认账户(0059 起默认按 (池, system) 唯一,
 * 同 system 旧默认原子清除 —— 跨环境共用同一个默认账户)。 */
export function setDefault(id: number) {
  return http.post<AuthSession>(`/auths/${id}/default`).then((r) => r.data)
}

/** 反查面板数据:谁在装载这个账户(身份条目 + 场景引用,可见性过滤在后端)。 */
export function getReferences(id: number) {
  return http.get<AuthReferences>(
    `/auths/${id}/references`).then((r) => r.data)
}

export function testConnection(id: number) {
  return http.post<TestResult>(`/auths/${id}/test`).then((r) => r.data)
}

export interface AuthSessionSecrets extends AuthSession {
  password: string
}

/** 详情;includeSecrets=true 时后端附解密明文密码(内网测试环境策略,
 *  2026-08-25 认证改造设计 — 供场景配置页快照拷贝)。 */
export function get(
  id: number,
  includeSecrets = false,
): Promise<AuthSession | AuthSessionSecrets> {
  return http
    .get<AuthSession | AuthSessionSecrets>(`/auths/${id}`, {
      params: includeSecrets ? { include_secrets: true } : undefined,
    })
    .then((r) => r.data)
}
