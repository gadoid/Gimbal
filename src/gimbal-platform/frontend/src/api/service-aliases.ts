/**
 * api/service-aliases.ts — 身份条目注册表 API client(registry 重构 §3)。
 *
 * 条目 = 环境下的服务调用身份:aliasName 引用键(规约延续
 * `<服务名>-<后缀>`,注入键 = 条目名)、baseService 服务锚、envId 必填、
 * ref 引用账户(refMode default=取 (system,env) 默认账户 | username=
 * 指定用户名)。地址归实例(services/instances),凭证归账户(/auths)。
 *
 * 读全员 / 写 admin;plate 走派生强约束(目录 ∪ 主档 plate),external
 * 显式 baseService(主档第三方服务)。q 检索覆盖 alias/base/slot。
 */
import http from '@/api/http'
import type { AuthReferences } from '@/api/auth_sessions'

export type AliasKind = 'plate' | 'external' | 'integration'

export interface ServiceAliasRow {
  aliasName: string
  baseService: string
  /** 注入键 = 条目名(恒等于 aliasName;null = 旧数据无条目名) */
  slot: string | null
  /** 接入三态(自主档派生):plate 受管 | external 第三方 | integration 集成件 */
  kind: AliasKind
  /** 条目归属环境(新架构必填;null = 旧数据兜底) */
  envId: number | null
  /** 账户引用:default=取 (system,env) 默认账户 | username=指定用户名 */
  refMode: 'default' | 'username'
  refUsername: string | null
  display: string
  createdAt: string | null
  updatedAt: string | null
  /** 会取到这个条目名的场景数(列表随行下发;与账户列表的 scenarioRefCount 同一
   *  口径 —— 模板 / 方案绑定 / 执行配置 / 服务键都算,快照不进,不看可见性;与
   *  点开的反查侧板同一次扫描;null = 非列表回包,没算) */
  scenarioRefCount?: number | null
}

/** M4 Page 信封(§6.3)。 */
export interface AliasPage {
  items: ServiceAliasRow[]
  total: number
  page: number
  pageSize: number
}

export function listAliases(
  params?: {
    base?: string
    /** 条目名精确过滤(q 是 alias/base/display 的子串模糊匹配且分页 —— 「按名确认
     *  某一条目在不在」要用这个,第二十一轮评审 P2-03) */
    alias?: string
    q?: string
    page?: number
    page_size?: number
  },
): Promise<AliasPage> {
  return http
    .get<AliasPage>('/service-aliases', { params })
    .then(({ data }) => data)
}

/** 条目的被引用反查(与账户的反查同一个回包形状):identityRefs 就是这个条目
 *  自己;scenarioRefs = 模板 / 快照里引用了它的场景,场景名按查看权限过滤、
 *  读不到的只计数。读全员。 */
export function getAliasReferences(aliasName: string): Promise<AuthReferences> {
  return http
    .get<AuthReferences>(`/service-aliases/${encodeURIComponent(aliasName)}/references`)
    .then(({ data }) => data)
}

/** 全量便利(画像页/工作台卡等小池消费方)。 */
export function listAllAliases(base?: string): Promise<ServiceAliasRow[]> {
  return listAliases({ base, page: 1, page_size: 200 }).then((p) => p.items)
}

/** 写成功后的回刷钩子。条目缓存(utils/alias-cache)是模块级单源,写路径却
 *  分散在四个面(服务管理抽屉 / 条目子页 / 凭证两页的批量换绑 / 编排页建条目)
 *  —— 此前只有服务管理自己那份写后重拉,换绑完回到服务管理页、执行配置页
 *  看到的还是旧账户(2026-12-29 外部评审「换绑后旧账户缓存」)。放在 api 层:
 *  每个写成功都通知,新增的写路径不会再漏。api 不反向依赖 utils —— 由缓存在
 *  模块加载时登记。 */
let mutatedListener: (() => void) | null = null
export function onAliasMutated(listener: () => void): void {
  mutatedListener = listener
}
function afterWrite<T>(p: Promise<T>): Promise<T> {
  return p.then((r) => {
    mutatedListener?.()
    return r
  })
}

export function createAlias(input: {
  aliasName: string
  /** 接入:缺省 plate(目录派生强约束);external 跳过目录校验 */
  kind?: 'plate' | 'external'
  /** external 须显式 baseService(主档第三方服务) */
  baseService?: string | null
  /** 重构新维度:环境(缺省 = 平台默认环境兜底) */
  envId?: number | null
  /** 账户引用:default | username(配 refUsername) */
  refMode?: 'default' | 'username'
  refUsername?: string
  display?: string
}): Promise<ServiceAliasRow> {
  return afterWrite(http.post<ServiceAliasRow>('/service-aliases', input)
    .then(({ data }) => data))
}

/** aliasName/baseService/envId 是条目实体键 —— 不可改;可改 ref 与展示名。 */
export function patchAlias(
  aliasName: string,
  input: { refMode?: 'default' | 'username';
           refUsername?: string | null;
           display?: string | null },
): Promise<ServiceAliasRow> {
  return afterWrite(http
    .patch<ServiceAliasRow>(`/service-aliases/${encodeURIComponent(aliasName)}`, input)
    .then(({ data }) => data))
}

export function deleteAlias(aliasName: string): Promise<void> {
  return afterWrite(http
    .delete(`/service-aliases/${encodeURIComponent(aliasName)}`)
    .then(() => undefined))
}

/** 批量换绑一次的条数上限 —— 与后端同一上限(AliasRebindIn.aliases 的
 *  max_length=100)。弹窗据此限制可勾选的条数:此前前端能提交 101 条、
 *  后端最多收 100(2026-12-26 第三轮评审 P3-01)。 */
export const REBIND_MAX_ALIASES = 100

/** P02 批量换绑(v0.43 定稿):发起账户(fromUsername,同 system)的一批
 *  「指定用户名引用」条目整批改指 toUsername —— 事务整批成功或失败,
 *  无部分成功。「原绑定未变」= 每条当前仍引用 fromUsername(旧值只有这
 *  一个,不另收逐条期望值;服务端读取即加行锁,并发写入不会互相覆盖):
 *  已改走 / 条目系统与发起账户不符 / 跟随默认的条目混进清单 → 409
 *  (detail 带当前值,刷新重取);from === to → 422。跟随默认的条目不参与
 *  (保持跟随语义,想换跟随取用请去设默认账户)。 */
export function rebindAliases(input: {
  system: string
  fromUsername: string
  toUsername: string
  aliases: string[]
  /** 目标账户与所属池(2026-12-26 第三轮评审 P1-02):换绑只写用户名,条目换绑
   *  后在池里真正取到哪一行由取用规则定;弹窗的逐条预演用的是打开那一刻的池
   *  —— 服务端按这份声明在同一事务里重演逐条取用,取到的不是这个账户的整批
   *  拒绝(409 rebind_target_drift);账户与声明对不上 422 */
  toAccountId: number
  toSource: 'personal' | 'project'
  /** 个人池带 null */
  toProjectId: number | null
}): Promise<ServiceAliasRow[]> {
  return afterWrite(http.post<ServiceAliasRow[]>('/service-aliases/rebind', input)
    .then(({ data }) => data))
}

/** W11 三态分类读面:服务键集 → plate(受管)/external(第三方)/
 *  unknown(未登记,保存告警口径)。编排器徽标与保存告警的数据源。 */
export interface ServiceKinds {
  plate: string[]
  external: string[]
  unknown: string[]
}

export function classifyServices(services: string[]): Promise<ServiceKinds> {
  return http
    .get<ServiceKinds>('/service-aliases/classify', {
      params: services.map((s) => ['services', s]),
    })
    .then(({ data }) => data)
}
