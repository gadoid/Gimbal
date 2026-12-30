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
 */
import type { PreviewRequest, EffectiveConfigPreview } from '@/api/runs'
import type { SchemeV2 } from '@/api/scenario-composer'
import { explicitBindingOf } from '@/utils/run-bindings'
import { execChoiceToRequest, selectedVersion } from '@/utils/run-precheck'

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

/** 另存(复制派生)的体:写入体 + 新名字,不带修订校验(POST 建新行)。
 *  固定的执行配置与账户组合照带 —— 副本保留固定(v0.27),绑定同一做法。 */
export function schemeDuplicateBody(
  s: SchemeV2, name: string,
): SchemeWriteBody {
  return { ...schemeWriteBody(s), name }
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
    ...execChoiceToRequest(args.execChoice ?? ''),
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
 *  自动保存」)。名字由调用方给(执行配置两份清单、当前项目的组合)。 */
export function schemeCarryOver(args: {
  scheme: SchemeV2
  execConfigNameOf: (id: number) => string
  comboNameOf: (id: number) => string
}): CarryOverItem[] {
  const { scheme: s, execConfigNameOf, comboNameOf } = args
  const o = s.options
  const stepTo = o?.step_to
  const runs = o?.n_runs ?? 1
  const parallel = o?.parallel ?? 1
  return [
    { label: '数据集', value: s.dataSetSelection.length ? `${s.dataSetSelection.length} 个` : '全量基线' },
    { label: '断言注入', value: s.injectionEntryIds.length ? `${s.injectionEntryIds.length} 条` : '无' },
    {
      label: '存量方案绑定',
      value: Object.values(s.serviceBindings).filter((b) => explicitBindingOf(b)).length
        ? `${Object.values(s.serviceBindings).filter((b) => explicitBindingOf(b)).length} 条` : '无',
    },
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
