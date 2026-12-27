/**
 * api/execConfigs.ts — 执行配置 API client(执行配置分层①)。
 *
 * 执行配置 = 场景外部支撑的跨场景载体:在哪(envId)/以谁(bindings)/
 * 带什么业务参数(carryOverrides)。个人面(全员,owner 隔离);一套
 * 默认 + 若干命名,新建可自现有配置复制。
 *
 * 零凭证值、零地址值(设计方案 §4):凭证由池按 (system, env, slot)
 * 解析、地址由部署表按 (目录服务, env) 解析 —— 这里只存引用键,
 * 条目名是名字,跨区可移植。
 */
import http from '@/api/http'

/** 按系统的子配置:aliases = 本配置采用的调用身份条目名(声明侧;管理
 *  范围语义 —— 圈定就绪度/拨测/凭证引导范围,执行链不消费 §8.10;
 *  可选 = 存量行未圈定,前端按 bindings 声明键推导);bindings = {身份面: 条目名} */
export interface SystemSubConfig {
  service: string
  aliases?: string[]
  bindings: Record<string, string>
  /** 计划切片 5:条目 = {"value": <JSON>} | {"removed": true} 严格
   *  union(null = 显式注入 JSON null;存量裸形 str|null 兼容读写)。
   *  删键 = 不覆盖,走层序合成 */
  carryOverrides: Record<string, CarryOverrideEntry | string | null>
  /** §11.4 remove 指针(相对该服务对象)。本页不编辑:装载时原样保留、
   *  保存时原样回写(后端对 systems 是整体替换,不回写 = 清空)。 */
  carryRemovals?: string[]
  /** 映射来源(2026-12-17):{参与者键: 身份条目名},基础服务 = 本条
   *  的 service。执行配置页自第二步第二片起在节点内编辑(装载进行编辑态、
   *  保存时提交;空则省键 —— 后端对空值不存不回)。 */
  participants?: Record<string, string>
  /** 引用模式(第四步第一片,2026-12-27):条目不直接写 participants,而是
   *  引用一份参与者组合(项目资源 accountCombos.kind = 'participant')、只存
   *  差异 overrides。生效映射 = 组合在该服务上的映射 ∪ overrides,后端装载
   *  时展开。三个键只在引用时下发(直接配置不带;空 overrides 不带键);只许
   *  项目配置引用本项目的参与者组合(422 exec_config_reference_scope)。
   *  执行配置页自第三片(台账 §3.180)起可创建与编辑 —— 切换 / 覆盖 / 解除
   *  引用,判定在 utils/exec-config-reference.ts;另存为个人配置时引用条目
   *  展开成直接配置。 */
  mode?: 'reference'
  comboRef?: number
  overrides?: Record<string, string>
}

/** carryOverrides 条目 union(与 schemas/carry.CarryEntry 同形)。 */
export type CarryOverrideEntry =
  | { value: unknown; removed?: false }
  | { removed: true }

/** 项目执行配置的位名(与后端登记逐一对应,授权体系切片 2b ④;适配在
 *  utils/rowCaps.ts)。个人执行配置行没有项目上界,不带这个键。 */
export const EXEC_CONFIG_BITS = ['edit', 'delete', 'setDefault'] as const
export type ExecConfigCapabilities = Record<(typeof EXEC_CONFIG_BITS)[number], boolean>

export interface ExecConfigRow {
  id: number
  name: string
  isDefault: boolean
  /** 内容版本(0072):内容变化(名称/载荷)由行级触发器推进;设默认
   *  与时间戳写不推进。编辑保存按打开草稿时的版本 CAS。 */
  revision: number
  /** 配置级元信息(v7,列表识别用;执行链不消费) */
  description?: string
  tags?: string[]
  systems: SystemSubConfig[]
  scope?: 'user' | 'project'
  /** 行能力位:只有项目行带(个人行没有项目上界) */
  capabilities?: ExecConfigCapabilities
}

export interface ExecConfigCreateInput {
  name: string
  description?: string
  tags?: string[]
  systems?: SystemSubConfig[]
  isDefault?: boolean
  // UPC M4 切片 12(D6):scope/projectId 请求体字段退役 —— 个人面 =
  // POST /exec-configs;项目变体走 createProjectExecConfig(路径唯一归属)
}

export interface ExecConfigUpdateInput {
  /** CAS 版本(0072,验收 8):必填 —— 按打开草稿时的版本保存;
   *  过期 409 exec_config_revision_conflict 带当前 revision,前端保留
   *  未保存草稿供比对后重试。 */
  expectedRevision: number
  name?: string
  /** None/缺省 = 不改;"" / [] = 显式清空 */
  description?: string
  tags?: string[]
  systems?: SystemSubConfig[]
}

/** 配置列表(默认在前;重名 409 exec_config_name_exists)= 本人个人
 *  配置(跨项目聚合保留清单里的「个人面」)。项目变体走
 *  listProjectExecConfigs(切片 12:?projectId= 退役,再带 422 指路)。 */
export function listExecConfigs(): Promise<ExecConfigRow[]> {
  return http.get<ExecConfigRow[]>('/exec-configs').then(({ data }) => data)
}

export function createExecConfig(
  body: ExecConfigCreateInput,
): Promise<ExecConfigRow> {
  return http.post<ExecConfigRow>('/exec-configs', body)
    .then(({ data }) => data)
}

export function getExecConfig(id: number): Promise<ExecConfigRow> {
  return http.get<ExecConfigRow>(`/exec-configs/${id}`)
    .then(({ data }) => data)
}

/** 合并式 PATCH(v7 起):按键更新 payload —— 只传 systems 不抹
 *  description/tags;None=不改、""/[]=显式清空。本页保存仍传全量字段。 */
export function updateExecConfig(
  id: number,
  body: ExecConfigUpdateInput,
): Promise<ExecConfigRow> {
  return http.patch<ExecConfigRow>(`/exec-configs/${id}`, body)
    .then(({ data }) => data)
}

/** 置为默认(环境链位④载体 + carry 个人默认;后端原子切换) */
export function setDefaultExecConfig(id: number): Promise<ExecConfigRow> {
  return http.post<ExecConfigRow>(`/exec-configs/${id}/default`)
    .then(({ data }) => data)
}

/** 复制为命名变体(§4「新建可自现有配置复制」;副本恒非默认) */
export function copyExecConfig(
  id: number,
  name: string,
): Promise<ExecConfigRow> {
  return http.post<ExecConfigRow>(`/exec-configs/${id}/copy`, { name })
    .then(({ data }) => data)
}

export function deleteExecConfig(id: number): Promise<void> {
  return http.delete(`/exec-configs/${id}`).then(() => undefined)
}

// ── 项目变体(切片 7 项目路径;M4 切片 11 exec-configs 模块消费;P05 共用
// 编辑器 2026-12-26 起整套齐)────────────────────────────────────────
// 路径项目 = 唯一归属:请求体**不得**带 scope / projectId —— 切片 12 起
// 后端对这两个键一律 422 指路(旧注释写「必须带 scope:'project'」是错的,
// 照它写的 createProjectExecConfig 真实环境必 422,见该函数的说明)。
// 读 = 项目成员,写 = 项目管理员;被替代的全局 `?projectId=` 参数随
// 切片 12 调用方迁移退役 —— 新代码一律走项目路径。

export function listProjectExecConfigs(
  projectId: number,
): Promise<ExecConfigRow[]> {
  return http.get<ExecConfigRow[]>(`/projects/${projectId}/exec-configs`)
    .then(({ data }) => data)
}

/** 读一份项目变体的当前内容(读 = 项目成员)。项目行在全局入口
 *  `/exec-configs/{id}` 按不存在处理(404)——「另存为个人配置」的底可能是
 *  项目的(跟随项目默认 / 显式选了项目配置 / 方案固定),要走这里读。 */
export function getProjectExecConfig(
  projectId: number, configId: number,
): Promise<ExecConfigRow> {
  return http.get<ExecConfigRow>(`/projects/${projectId}/exec-configs/${configId}`)
    .then(({ data }) => data)
}

/** 新建项目执行配置(路径 = 唯一归属;写门 = 表 C exec_config.manage)。
 *  请求体与个人面同一个 schema(ExecConfigCreate)—— 不得带
 *  scope/projectId:后端一律 422 指路(切片 12)。此前这里多塞了
 *  ``scope:'project'``,真实环境新建必 422(测试 mock 了 API 没暴露),
 *  P05 切片一(2026-12-26)修正;并补上 systems 入参(另存并调整用)。 */
export function createProjectExecConfig(
  projectId: number,
  body: ExecConfigCreateInput,
): Promise<ExecConfigRow> {
  return http.post<ExecConfigRow>(`/projects/${projectId}/exec-configs`, body)
    .then(({ data }) => data)
}

export function deleteProjectExecConfig(
  projectId: number, configId: number,
): Promise<void> {
  return http.delete(`/projects/${projectId}/exec-configs/${configId}`)
    .then(() => undefined)
}

/** 改一份项目变体(P05 共用编辑器):CAS 与个人面同一个请求体
 *  (``expectedRevision`` 必填,按打开草稿时的版本保存;过期 409
 *  ``exec_config_revision_conflict``)。写门 = 表 C exec_config.manage。 */
export function updateProjectExecConfig(
  projectId: number, configId: number, body: ExecConfigUpdateInput,
): Promise<ExecConfigRow> {
  return http.patch<ExecConfigRow>(
    `/projects/${projectId}/exec-configs/${configId}`, body)
    .then(({ data }) => data)
}

/** 项目内复制为命名变体(P05 共用编辑器):副本恒非默认、同 scope。 */
export function copyProjectExecConfig(
  projectId: number, configId: number, name: string,
): Promise<ExecConfigRow> {
  return http.post<ExecConfigRow>(
    `/projects/${projectId}/exec-configs/${configId}/copy`, { name })
    .then(({ data }) => data)
}

export function setDefaultProjectExecConfig(
  projectId: number, configId: number,
): Promise<ExecConfigRow> {
  return http.post<ExecConfigRow>(
    `/projects/${projectId}/exec-configs/${configId}/default`)
    .then(({ data }) => data)
}

/** ③ 关联枢纽:配置 carryOverrides vs plate 面的 diff(orphaned = 覆盖了
 * 但面已没有;uncovered = 面有而未覆盖=按层序合成的部分)。 */
export interface ExecConfigDriftService {
  service: string
  orphaned: string[]
  uncovered: string[]
}

export function execConfigDrift(id: number): Promise<{
  services: ExecConfigDriftService[]
  plateReachable: boolean
}> {
  return http.get(`/exec-configs/${id}/drift`).then(({ data }) => data)
}
