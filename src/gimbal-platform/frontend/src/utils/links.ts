/**
 * links.ts — 路由拼接的唯一出口。
 *
 * id 可能含空格 / 非 ASCII,统一走 encodeURIComponent(前端路由段语义)。
 * 数据集独立路由已退役(D1,重构方案 Phase 2 批次 0),对应 URL 助手一并移除。
 */
export function executionUrl(id: number | string): string {
  return `/executions/${encodeURIComponent(String(id))}`
}

/** 执行器(执行设计 §1):发起入口升为页面 */
export function runnerUrl(): string {
  return '/run'
}

/** 执行记录 · 批次归并视图(§1.2):队列 N 条按 batch_id 归并查看 */
export function executionsBatchUrl(batchId: string): string {
  return `/executions?batch_id=${encodeURIComponent(batchId)}`
}

/** 场景详情页(数据驱动的可读渲染) */
export function scenarioDetailUrl(scenarioId: string): string {
  return `/scenarios/${encodeURIComponent(scenarioId)}/detail`
}

export function composerUrl(scenarioId: string, step = 1): string {
  return `/composer/${encodeURIComponent(scenarioId)}?step=${step}`
}

/** 编排器,并直接打开运行配置弹窗(场景详情页「配置运行…」的落点:到了
 *  就选方案 / 数据集 / 凭证来源,不必先找到「运行」按钮)。不预选方案;
 *  预选某个方案的是工作台那条 `?runScheme=` 深链。 */
export function composerRunUrl(scenarioId: string): string {
  return `${composerUrl(scenarioId)}&run=1`
}

/** 编排器,并打开运行弹窗预选某个方案(方案工作台「▶ 运行此方案」)。第三步
 *  第二片起方案卡的快捷运行在预检未过 / 没完成 / 方案版本冲突时也转到这里
 *  (弹窗按最新的方案重算预检,给出逐行原因与去处);`credentialSource` 给了
 *  就随 `runCred` 带过去 —— 用户在快捷运行的小弹层里选了项目凭证,转过去后
 *  弹窗仍用它,不静默换回个人凭证。 */
export function composerRunSchemeUrl(
  scenarioId: string, schemeId: string,
  opts: { credentialSource?: 'personal' | 'project' } = {},
): string {
  const cred = opts.credentialSource === 'project' ? '&runCred=project' : ''
  return `${composerUrl(scenarioId)}&runScheme=${encodeURIComponent(schemeId)}${cred}`
}

/** 断言管理编辑器 — 场景级注册表(spec v2 §7)。
 *  entryId 给定时带 `?entry=` —— 编辑器进入「聚焦单条」态(只渲染该条);
 *  省略则进全量视图(列表 + 手工新建)。 */
export function scenarioAssertionsUrl(scenarioId: string, entryId?: string): string {
  const base = `/scenarios/${encodeURIComponent(scenarioId)}/assertions`
  return entryId ? `${base}?entry=${encodeURIComponent(entryId)}` : base
}

/** 方案工作台(spec 2026-09-14 §6);schemeId 用于深链右栏选中态 */
export function scenarioSchemesUrl(scenarioId: string, schemeId?: string): string {
  const base = `/scenarios/${encodeURIComponent(scenarioId)}/schemes`
  return schemeId ? `${base}?scheme=${encodeURIComponent(schemeId)}` : base
}

/** 个人令牌页,进入「检查调用」(第五步 5-2;页面稿 P13)。方案工作台反向
 *  进入时带场景与方案、不带令牌(`pick`:到那边在横幅里选一枚令牌);给了
 *  tokenId 就直接打开那一枚的弹窗。`kind` 给了就预选种类。 */
export function tokenCheckCallUrl(opts: {
  tokenId?: number | string
  scenarioId?: string
  schemeId?: string
  kind?: 'standard' | 'raw' | 'adhoc'
} = {}): string {
  const q = new URLSearchParams()
  q.set('checkCall', opts.tokenId != null ? String(opts.tokenId) : 'pick')
  if (opts.scenarioId) q.set('scenarioId', opts.scenarioId)
  if (opts.schemeId) q.set('schemeId', opts.schemeId)
  if (opts.kind) q.set('kind', opts.kind)
  return `/profile/tokens?${q.toString()}`
}

/** 项目凭证页签(多用户执行改造第一批:直达 ?tab=credentials) */
export function projectCredentialsUrl(projectId: number | string): string {
  return `/projects/${encodeURIComponent(String(projectId))}/exec-configs?tab=credentials`
}
