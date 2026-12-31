/**
 * scheme-workbench.ts — 方案工作台的**纯函数**单源(第三步第四片 P10;
 * 页面稿 P10;台账 §3.155)。
 *
 * 工作台此前只有保存一条动线,保存体 / 复制体在视图里就地解构;组合、
 * 待修复、生效预览接进来之后,「这个方案的预览入参长什么样」「方案自带的
 * 绑定遮蔽了组合的哪些条目」「待修复的原因怎么读」「另存会带过去什么」
 * 要有唯一的出处。与 utils/run-bindings 同一原则:不取数、不持状态,
 * 视图与分区组件只消费。
 *
 * 口径都对后端(页面上说的 = 派发时做的):
 * - 组合垫底:方案自带的显式绑定与组合条目落在同一个服务键上时,方案的
 *   那条胜出(后端 account_combo.pad_bindings,v4 §3.1);
 * - 待修复:blocked 的方案经普通保存不得改绑(409 scheme_repair_required),
 *   只有 rebind-combo / confirm-no-combo 两条修复命令能回到 ready;
 * - 预览入参 = 按这个方案发起时选「跟随」的那一份:不带执行配置的两个键,
 *   后端按「方案固定 > 项目默认」自己定 —— 与方案卡 ▶、运行弹窗的「跟随」
 *   同一条链(运行弹窗的 previewBody 同形)。
 *
 * 改造计划 S11(台账 §3.202;收敛稿 §3 第 3 条):方案按读面的 `compatKind` 分
 * 新方案与旧兼容方案。保存 / 重命名切到新编辑命令(PATCH,台账 §3.194)—— 体只给
 * 可编辑字段、永不含绑定三字段;绑定动了(只在兼容区)或读面缺实体 / 修订才走整稿
 * PUT。新建与「转新」的另存不带旧人员绑定;旧方案另存明确选保留兼容或转新。旧方案
 * 的来源一句话、原条件与当前工作条件的差异行也在这里。
 */
import type { PreviewParticipant, PreviewRequest, EffectiveConfigPreview } from '@/api/runs'
import {
  EMPTY_RUN_OPTIONS, type SchemeCreateBody, type SchemeEditBody, type SchemeV2,
} from '@/api/scenario-composer'
import { explicitBindingOf } from '@/utils/run-bindings'
import {
  EXEC_CHOICE_PROJECT_DEFAULT, execChoiceToRequest, selectedVersion, type ExecChoice,
} from '@/utils/run-precheck'
import type { ProjectEntries } from '@/utils/exec-contract'

export type CredentialSource = 'personal' | 'project'

// ── 写入体 ─────────────────────────────────────────────────────────

/** 方案保存 / 重命名 / 另存的请求体:整稿,但**不回传读面事实** —— 主键与
 *  系统位(方案身份、默认标记、修复状态与原因、修订号)。此前随整稿一并
 *  回传、由后端丢弃;显式剥掉,契约一旦收紧(未知键 422)不至于在工作台
 *  这一处先红。保存与重命名另带 expectedRevision(读取时的修订,CAS)。 */
export type SchemeWriteBody = Omit<SchemeV2, 'schemeId' | 'isDefault'>

export function schemeWriteBody(s: SchemeV2): SchemeWriteBody {
  const {
    schemeId: _schemeId, isDefault: _isDefault, schemeUid: _schemeUid,
    repairStatus: _repairStatus, repairReason: _repairReason,
    revision: _revision,
    compatKind: _compatKind, compatReasons: _compatReasons,
    ...rest
  } = s
  return rest
}

/** 普通保存 / 重命名的体:写入体 + 修订校验(评审三轮 P2-10:并发保存不是
 *  最后写入覆盖)。读面没带修订号(旧后端)就不带 —— 后端不校验。 */
export function schemeSaveBody(
  s: SchemeV2,
): SchemeWriteBody & { expectedRevision?: number } {
  return {
    ...schemeWriteBody(s),
    ...(s.revision != null ? { expectedRevision: s.revision } : {}),
  }
}

/** 另存(复制派生)的体,不带修订校验(POST 建新行)。两种(改造计划 S11):
 *  - `fresh`(转新 / 新方案):只有名称、数据行、断言注入、运行选项 —— **不带旧人员
 *    绑定**(固定执行配置 / 账户组合 / 服务绑定),副本按工作选择 / 项目默认解析;
 *  - `keep`(保留兼容,只对旧兼容方案):写入体 + 新名字,固定与组合绑定照带
 *    (v0.27),副本仍是旧兼容方案。调用方必须明说哪一种。 */
export type SchemeDuplicateMode = 'keep' | 'fresh'

export function schemeDuplicateBody(
  s: SchemeV2, name: string, mode: SchemeDuplicateMode,
): SchemeCreateBody {
  if (mode === 'keep') return { ...schemeWriteBody(s), name }
  return { name, dataSetSelection: s.dataSetSelection, injectionEntryIds: s.injectionEntryIds, options: s.options }
}

/** 新建方案的体:只有名称、数据行、断言注入与全默认的运行选项 —— 不带旧人员绑定
 *  (改造计划 S11 完成判据「新建、新方案另存均不带旧人员绑定」)。 */
export function schemeCreateBody(args: { name: string }): SchemeCreateBody {
  return {
    name: args.name, dataSetSelection: [], injectionEntryIds: [],
    options: { ...EMPTY_RUN_OPTIONS },
  }
}

// ── 兼容分类(改造计划 S10 后端一片;S11 界面分开显示)──────────────────

/** 旧兼容方案?(读面 `compatKind === 'compat'`:带固定配置 / 直绑组合 / 服务绑定,
 *  或待修复;旧后端的读面没有这个键 = 按新方案看。)与 utils/run-precheck 的
 *  schemeKeepsOwnConfig 同一个判定,这里给工作台与组合页签一个不带请求语义的名字。 */
export function schemeIsCompat(s: Pick<SchemeV2, 'compatKind'> | null | undefined): boolean {
  return s?.compatKind === 'compat'
}

/** 这一行能不能走新编辑命令:实体 + 修订两样都在(命令必带版本对;旧后端的读面
 *  缺任一样 → 只能整稿 PUT)。 */
export function schemeCanEdit(s: SchemeV2 | null | undefined): boolean {
  return typeof s?.revision === 'number' && !!s.schemeUid
}

/** 编辑区保存 / 重命名的 PATCH 体:版本对取**已保存的那一行**(读取时的修订,并发保存
 *  不是最后写入覆盖);默认方案只给运行选项(数据行与断言注入后端 422
 *  `scheme_edit_default_restricted`),其余给数据行 / 断言注入 / 运行选项。绑定三字段
 *  永不出现(后端 422 `scheme_edit_binding_forbidden`)。名称只在重命名时给。 */
export function schemeEditBody(
  saved: SchemeV2, draft: SchemeV2, fields: { name?: string } = {},
): SchemeEditBody {
  const version = selectedVersion(saved)
  if (!version.expectedSchemeUid || version.expectedRevision == null) {
    throw new Error('这个方案的读面没有版本对(实体 + 修订),不能走新编辑命令')
  }
  return {
    expectedSchemeUid: version.expectedSchemeUid,
    expectedRevision: version.expectedRevision,
    ...(fields.name != null ? { name: fields.name } : {}),
    ...(saved.isDefault ? {} : {
      dataSetSelection: draft.dataSetSelection,
      injectionEntryIds: draft.injectionEntryIds,
    }),
    options: draft.options,
  }
}

/** 草稿里绑定三字段相对已保存的那一行动没动(显式列按 null 归一,服务绑定按内容比)。
 *  动了只能走整稿 PUT —— 新编辑命令不收绑定;没动走 PATCH,旧绑定原值保留。 */
export function schemeBindingsChanged(draft: SchemeV2, saved: SchemeV2): boolean {
  return (draft.execConfigId ?? null) !== (saved.execConfigId ?? null)
    || (draft.accountComboId ?? null) !== (saved.accountComboId ?? null)
    || JSON.stringify(draft.serviceBindings ?? {}) !== JSON.stringify(saved.serviceBindings ?? {})
}

export type SchemeSaveRoute = 'patch' | 'put'

/** 保存走哪条路(改造计划 S11):能走新编辑命令且绑定没动 → `patch`;绑定动了(只在
 *  兼容区改固定 / 组合 / 服务绑定)→ `put`;读面缺实体 / 修订(旧后端)→ `put`。
 *  `schemeEdit` = false(S15:新方案编辑这个入口对本项目关着)→ 恒 `put` —— 回退到
 *  整稿保存,后端的新编辑命令对关着的项目另有 403 闸。 */
export function schemeSaveRoute(
  draft: SchemeV2, saved: SchemeV2, schemeEdit = true,
): SchemeSaveRoute {
  if (!schemeEdit || !schemeCanEdit(saved) || schemeBindingsChanged(draft, saved)) return 'put'
  return 'patch'
}

/** 重命名的 PATCH 体:只有名称 + 版本对(没给的字段后端不动 —— 数据行 / 断言注入 /
 *  运行选项 / 绑定都保持原值)。旧后端的读面缺版本对、或新方案编辑对本项目关着
 *  (S15 的 `schemeEdit` = false)时返回 null,调用方退回整稿 PUT。 */
export function schemeRenameBody(
  s: SchemeV2, name: string, schemeEdit = true,
): SchemeEditBody | null {
  if (!schemeEdit) return null
  const version = selectedVersion(s)
  if (!version.expectedSchemeUid || version.expectedRevision == null) return null
  return { expectedSchemeUid: version.expectedSchemeUid, expectedRevision: version.expectedRevision, name }
}

// ── 方案名 ─────────────────────────────────────────────────────────

/** 复制派生的缺省名(与工作台既有做法一致) */
export function duplicateName(name: string): string {
  return `${name} 副本`
}

/** 另存的名字合不合法(与后端 RunScheme.name 同口径:min 1 / max 64,
 *  「默认方案」是保留名 —— 非默认方案不得占用)。合法返回 null。 */
export function schemeNameError(name: string): string | null {
  const trimmed = name.trim()
  if (!trimmed) return '方案名不能为空'
  if (trimmed.length > 64) return '方案名最长 64 个字符'
  if (trimmed === '默认方案') return '「默认方案」是保留名,不能用作新方案的名字'
  return null
}

// ── 生效预览入参 ───────────────────────────────────────────────────

/** 方案工作台 → 生效预览(POST /runs/preview)的入参:按这个方案发起时
 *  选「跟随」的那一份,与运行弹窗的 previewBody 同形 ——
 *  - 绑定 = 方案自带的显式绑定(非空 alias 才算,utils/run-bindings 单源;
 *    没有就显式带 `{}`:请求带了绑定就只认请求,与派发「只认请求」同款);
 *  - 凭证来源:场景在项目里才给(没有项目行 = 个人池,不带键);
 *  - 方案版本(实体 + 修订,成对):带了就与库里的当前版本比,别人刚改过
 *    409 scheme_revision_conflict —— 预览的不再是「调用方以为的那个方案」;
 *  - 执行配置的两个键**不带**:方案固定的那一行由后端按 schemeId 自己读,
 *    没固定就跟项目默认。 */
export function buildSchemePreviewBody(args: {
  scenarioId: string | null | undefined
  scheme: SchemeV2
  credentialSource?: CredentialSource
  execChoice?: string
  participantOverrides?: PreviewRequest['participantOverrides']
  /** 场景所属项目的新入口开放状态(S15):contractV2 开着才带契约标记;不给 = 兜底 */
  entries?: ProjectEntries | null
}): PreviewRequest | null {
  const { scenarioId, scheme } = args
  if (!scenarioId) return null
  const serviceBindings: Record<string, { alias: string }> = {}
  for (const [svc, b] of Object.entries(scheme.serviceBindings ?? {})) {
    // explicitBindingOf 只在 alias 非空时返回(且已去空白),空的不落键
    const alias = explicitBindingOf(b)?.alias
    if (alias) serviceBindings[svc] = { alias }
  }
  return {
    scenarioId,
    schemeId: scheme.schemeId,
    serviceBindings,
    ...(args.credentialSource ? { credentialSource: args.credentialSource } : {}),
    ...execChoiceToRequest(args.execChoice ?? '', args.entries),
    ...(args.participantOverrides?.length ? { participantOverrides: args.participantOverrides } : {}),
    ...selectedVersion(scheme),
  }
}

// ── 身份来源的文字 ─────────────────────────────────────────────────

/** 「身份与映射实际来自哪一套执行配置」(页面稿 P10:未绑定显示真实来源,
 *  无可继承项时标明未指定)。措辞与 utils/run-precheck.effectiveConfigLabel
 *  同一套(方案固定 · X / 跟随项目默认 · X)。
 *  - 方案固定了 → 一定是它(不看预览:固定的那一行由后端按方案读);
 *  - 没固定 → 看生效预览回传的「这次生效的是哪一行、由谁定」;还没解析到
 *    返回空串(调用方显示「解析中」,不能先说一个可能错的);
 *  - 预览回了但没有生效的行(项目没有默认配置)→ 未指定。 */
export function execSourceText(args: {
  pinnedId: number | null | undefined
  effective: Pick<EffectiveConfigPreview, 'execConfigId' | 'execConfigSource'> | null
  nameOf: (id: number) => string
}): string {
  const { pinnedId, effective, nameOf } = args
  if (pinnedId != null) return `方案固定 · ${nameOf(pinnedId)}`
  if (!effective) return ''
  const id = effective.execConfigId ?? null
  if (id == null) return '未指定(项目没有默认配置)'
  switch (effective.execConfigSource) {
    case 'project_default': return `跟随项目默认 · ${nameOf(id)}`
    case 'personal': return `我的配置 · ${nameOf(id)}`
    case 'project': return `项目配置 · ${nameOf(id)}`
    case 'scheme': return `方案固定 · ${nameOf(id)}`
    default: return `执行配置 · ${nameOf(id)}`
  }
}

// ── 账户组合(旧模式的兼容路径)─────────────────────────────────────

export interface ComboShadow {
  service: string
  /** 方案自带的那条(胜出) */
  schemeAlias: string
  /** 被遮蔽的组合条目 */
  comboAlias: string
}

/** 方案自带的显式绑定遮蔽了组合的哪些条目:组合永远垫底,同一个服务键上
 *  方案的显式绑定胜出(后端 pad_bindings)。按组合条目的顺序列出 —— 页面稿
 *  P10「保留可识别的旧显式绑定并提示遮蔽关系」。别名空的方案绑定不算显式
 *  (= 用服务键本身,不落键),不遮蔽。 */
export function comboShadowedServices(
  schemeBindings: Record<string, { alias?: string }> | null | undefined,
  comboEntries: ReadonlyArray<{ service: string; alias: string }> | null | undefined,
): ComboShadow[] {
  const out: ComboShadow[] = []
  for (const entry of comboEntries ?? []) {
    const eb = explicitBindingOf(schemeBindings?.[entry.service])
    if (eb) out.push({ service: entry.service, schemeAlias: eb.alias as string, comboAlias: entry.alias })
  }
  return out
}

/** 未绑定组合时的「推荐组合」= 项目的默认组合(§5.1:默认组合只作新方案
 *  预选提示,不参与解析 —— 所以是「推荐 · 应用」,点了才绑)。已绑定、或
 *  项目没有默认组合 → null。 */
export function recommendedCombo<T extends { id: number; isDefault: boolean }>(
  rows: ReadonlyArray<T> | null | undefined, boundId: number | null | undefined,
): T | null {
  if (boundId != null) return null
  return rows?.find((r) => r.isDefault) ?? null
}

// ── 待修复(§20.3)──────────────────────────────────────────────────

/** 读面投影后的修复原因 → 人话。后端只给两个投影码(combo_dependency_invalid
 *  是通用投影:不存在 / 无权 / 不可解析都落它;combo_cross_zone 仅当调用者
 *  可读目标组合时才给),这里不猜更多。 */
export function repairReasonText(reason: string | null | undefined): string {
  switch (reason) {
    case 'combo_cross_zone':
      return '原来绑定的账户组合在别的项目或空间(跨区),不能再用'
    case 'combo_dependency_invalid':
      return '原来绑定的账户组合已不存在,或当前无权查看'
    default:
      return '组合依赖受阻'
  }
}

/** 「确认无组合」的理由合不合法(后端 confirm_no_combo:去空白后非空,最长
 *  2048;理由是审计事实)。合法返回 null。 */
export function confirmReasonError(reason: string): string | null {
  const trimmed = reason.trim()
  if (!trimmed) return '请写明确认无组合的理由(审计留痕)'
  if (trimmed.length > 2048) return '理由最长 2048 个字符'
  return null
}

// ── 另存为方案:会带过去的字段 ─────────────────────────────────────

export interface CarryOverItem {
  label: string
  value: string
}

/** 另存为方案时随副本带过去的内容(页面稿 P10:明确列出将保存的字段)。
 *  方案只保存这些 —— 不含凭证与令牌,也不含运行弹窗 / 画布里「仅本次使用」
 *  的临时调整(那是请求级的,方案没有这个字段;解析稿 §1「临时调整不进入
 *  自动保存」)。名字由调用方给(执行配置两份清单、当前项目的组合)。
 *  `mode`(与 schemeDuplicateBody 同一个):`keep` 列全六样(旧方案保留兼容:
 *  固定 / 组合 / 服务绑定照带);缺省 `fresh` 只列三样 —— 转新的副本不带它们。 */
export function schemeCarryOver(args: {
  scheme: SchemeV2
  execConfigNameOf: (id: number) => string
  comboNameOf: (id: number) => string
  mode?: SchemeDuplicateMode
}): CarryOverItem[] {
  const { scheme: s, execConfigNameOf, comboNameOf } = args
  const o = s.options
  const stepTo = o?.step_to
  const runs = o?.n_runs ?? 1
  const parallel = o?.parallel ?? 1
  const content: CarryOverItem[] = [
    { label: '数据集', value: s.dataSetSelection.length ? `${s.dataSetSelection.length} 个` : '全量基线' },
    { label: '断言注入', value: s.injectionEntryIds.length ? `${s.injectionEntryIds.length} 条` : '无' },
  ]
  if (args.mode !== 'keep') {
    return [
      ...content,
      { label: '运行参数', value: `${stepTo != null ? `截断到第 ${stepTo} 步后` : '运行全部步骤'} · 每行 ${runs} 次 · 并发 ${parallel}` },
    ]
  }
  const explicit = Object.values(s.serviceBindings).filter((b) => explicitBindingOf(b)).length
  return [
    ...content,
    { label: '存量方案绑定', value: explicit ? `${explicit} 条` : '无' },
    {
      label: '运行参数',
      value: `${stepTo != null ? `截断到第 ${stepTo} 步后` : '运行全部步骤'} · 每行 ${runs} 次 · 并发 ${parallel}`,
    },
    {
      label: '固定执行配置',
      value: s.execConfigId != null ? `「${execConfigNameOf(s.execConfigId)}」` : '不固定(跟项目默认)',
    },
    {
      label: '账户组合',
      value: s.accountComboId != null ? `「${comboNameOf(s.accountComboId)}」` : '无',
    },
  ]
}

// ── 旧兼容方案:来源、当前工作条件、差异(改造计划 S11;收敛稿 §3 第 3 条)──────

/** 旧兼容方案「自带什么」的一句话(兼容区横幅、改选前的确认文案用)。读面给了
 *  `compatReasons` 就按它逐类点名(顺序固定);旧后端没给原因,按三类绑定的现值认;
 *  现值也认不出(三类都空却标了兼容)→ 不编,只说它是旧兼容方案。 */
export function compatSourceText(args: {
  scheme: SchemeV2
  execConfigNameOf: (id: number) => string
  comboNameOf: (id: number) => string
}): string {
  const { scheme: s, execConfigNameOf, comboNameOf } = args
  const reasons = s.compatReasons?.length ? s.compatReasons : (['pin', 'combo', 'bindings'] as const).filter((r) =>
    (r === 'pin' && s.execConfigId != null)
    || (r === 'combo' && s.accountComboId != null)
    || (r === 'bindings' && Object.values(s.serviceBindings ?? {}).some((b) => explicitBindingOf(b))))
  const parts: string[] = []
  for (const r of reasons) {
    if (r === 'pin' && s.execConfigId != null) parts.push(`固定了执行配置「${execConfigNameOf(s.execConfigId)}」`)
    else if (r === 'combo' && s.accountComboId != null) parts.push(`直绑账户组合「${comboNameOf(s.accountComboId)}」`)
    else if (r === 'bindings') {
      const n = Object.values(s.serviceBindings ?? {}).filter((b) => explicitBindingOf(b)).length
      if (n) parts.push(`自带 ${n} 条服务绑定`)
    } else if (r === 'blocked') parts.push('待修复(组合依赖失效)')
  }
  return parts.length ? parts.join('、') : '旧兼容方案'
}

/** 「当前工作条件」的一句话(兼容区横幅「原条件 vs 当前工作条件」的后半):
 *  跟随 = 项目默认;压过固定;显式选了哪一套(查不到按 id 点名)。 */
export function workingChoiceText(choice: ExecChoice, nameOf: (id: number) => string | undefined): string {
  if (choice === EXEC_CHOICE_PROJECT_DEFAULT) return '跟随项目默认(压过方案固定)'
  const id = Number(choice)
  if (choice === '' || !Number.isInteger(id) || id <= 0) return '跟随项目默认'
  const name = nameOf(id)
  return `显式选了「${name || `配置 #${choice}`}」`
}

export interface CompatDiffRow {
  key: string
  service: string
  display: string
  /** changed = 两边都有、身份或账户不同;only-own / only-working = 只在一边有 */
  kind: 'changed' | 'only-own' | 'only-working'
  /** 方案自己的条件下解析到的 */
  own: { identity: string | null; account: string | null }
  /** 当前工作条件下解析到的 */
  working: { identity: string | null; account: string | null }
}

/** 旧方案的原条件与当前工作条件的差异(按「服务键 + 参与者键」对位):身份或账户
 *  变了的格、只在一边有的格逐条列出;没变的不列。任一边还没解析到(null)→ 不下
 *  结论,空 —— 空数组的含义只在两边都解析到之后才是「没有差异」。 */
export function compatDiffRows(
  own: ReadonlyArray<PreviewParticipant> | null | undefined,
  working: ReadonlyArray<PreviewParticipant> | null | undefined,
): CompatDiffRow[] {
  if (!own || !working) return []
  const cell = (p: PreviewParticipant) => ({ identity: p.identity ?? null, account: p.account?.username ?? null })
  const same = (a: CompatDiffRow['own'], b: CompatDiffRow['own']) => a.identity === b.identity && a.account === b.account
  const keyOf = (p: PreviewParticipant): string => `${p.service}\u0000${p.key}`
  const workingBy = new Map(working.map((p) => [keyOf(p), p]))
  const ownKeys = new Set(own.map(keyOf))
  const out: CompatDiffRow[] = []
  for (const p of own) {
    const w = workingBy.get(keyOf(p))
    const kind = w ? 'changed' : 'only-own'
    const row: CompatDiffRow = {
      key: p.key, service: p.service, display: p.display, kind,
      own: cell(p), working: w ? cell(w) : { identity: null, account: null },
    }
    if (kind === 'only-own' || !same(row.own, row.working)) out.push(row)
  }
  for (const p of working) {
    if (ownKeys.has(keyOf(p))) continue
    out.push({
      key: p.key, service: p.service, display: p.display, kind: 'only-working',
      own: { identity: null, account: null }, working: cell(p),
    })
  }
  return out
}
