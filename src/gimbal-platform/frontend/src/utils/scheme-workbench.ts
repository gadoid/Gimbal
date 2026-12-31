/**
 * scheme-workbench.ts — 方案工作台的**纯函数**单源(第三步第四片 P10;
 * 页面稿 P10;台账 §3.155)。
 *
 * 工作台此前只有保存一条动线,保存体 / 复制体在视图里就地解构;组合、
 * 待修复、生效预览接进来之后,「这个方案的预览入参长什么样」「待修复怎么读」
 * 「另存会带过去什么」要有唯一的出处。与 utils/run-bindings 同一原则:
 * 不取数、不持状态,视图与分区组件只消费。
 *
 * **剥离兼容层批 2(0086,2026-12-31 用户拍板「可以改数据结构,但要剥离
 * 兼容层」)**:方案旧绑定三件套(固定执行配置 / 直绑组合 / 服务绑定)
 * 随列退役 —— 兼容分类(schemeIsCompat / compatSourceText / 差异行)、
 * 绑定变更路由(schemeBindingsChanged)、另存二选一(keep 形态)、组合
 * 遮蔽 / 推荐组合、修复理由话术全部下线。保存恒走新编辑命令 PATCH
 * (读面缺版本对才整稿 PUT);另存恒为 fresh(副本不带旧人员绑定)。
 *
 * 存留口径:
 * - 保存 / 重命名:新编辑命令 PATCH(改造计划 S10/S11)—— 体只给可编辑
 *   字段、永不含绑定字段(后端 422 `scheme_edit_binding_forbidden`);
 *   读面缺实体 / 修订(旧后端)才走整稿 PUT;
 * - 预览入参 = 按这个方案发起时选「跟随」的那一份:不带执行配置的两个键
 *   (后端按「请求显式 > 项目默认」自己定 —— 与方案卡 ▶、运行弹窗的
 *   「跟随」同一条链);
 * - 另存恒 fresh:只有名称、数据行、断言注入、运行选项。
 */
import type { PreviewRequest, EffectiveConfigPreview } from '@/api/runs'
import {
  EMPTY_RUN_OPTIONS, type SchemeCreateBody, type SchemeEditBody, type SchemeV2,
} from '@/api/scenario-composer'
import {
  execChoiceToRequest, selectedVersion, type ExecChoice,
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

/** 另存(复制派生)的体,不带修订校验(POST 建新行)。批 2(0086)起只有
 *  一种:副本不带旧人员绑定(固定执行配置 / 账户组合 / 服务绑定已随方案
 *  旧绑定退役,无从带起),按工作选择 / 项目默认解析。 */
export type SchemeDuplicateMode = 'fresh'

export function schemeDuplicateBody(
  s: SchemeV2, name: string, _mode?: 'fresh',
): SchemeCreateBody {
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

/** 这一行能不能走新编辑命令:实体 + 修订两样都在(命令必带版本对;旧后端的读面
 *  缺任一样 → 只能整稿 PUT)。 */
export function schemeCanEdit(s: SchemeV2 | null | undefined): boolean {
  return typeof s?.revision === 'number' && !!s.schemeUid
}

/** 编辑区保存 / 重命名的 PATCH 体:版本对取**已保存的那一行**(读取时的修订,并发保存
 *  不是最后写入覆盖);默认方案只给运行选项(数据行与断言注入后端 422
 *  `scheme_edit_default_restricted`),其余给数据行 / 断言注入 / 运行选项。绑定三字段
 *  永不出现(后端 422 `scheme_edit_binding_forbidden`;批 2 起方案本就没有绑定)。
 *  名称只在重命名时给。 */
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

export type SchemeSaveRoute = 'patch' | 'put'

/** 保存走哪条路(批 2 口径):能走新编辑命令 → `patch`;读面缺实体 / 修订
 *  (旧后端)→ `put`。绑定变更分支已随方案旧绑定退役(批 2 前绑定动了只能
 *  整稿 PUT —— 现在方案没有绑定,不存在这条路)。`schemeEdit` = false
 *  (S15:新方案编辑这个入口对本项目关着)→ 恒 `put` —— 回退到整稿保存,
 *  后端的新编辑命令对关着的项目另有 403 闸。 */
export function schemeSaveRoute(
  draft: SchemeV2, saved: SchemeV2, schemeEdit = true,
): SchemeSaveRoute {
  if (!schemeEdit || !schemeCanEdit(saved)) return 'put'
  return 'patch'
}

/** 重命名的 PATCH 体:只有名称 + 版本对(没给的字段后端不动 —— 数据行 / 断言注入 /
 *  运行选项都保持原值)。旧后端的读面缺版本对、或新方案编辑对本项目关着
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
 *  - 绑定 = 显式带空对象(批 2:方案不再自带绑定,`{}` = 明确不带,与派发
 *    「只认请求」同款);
 *  - 凭证来源:场景在项目里才给(没有项目行 = 个人池,不带键);
 *  - 方案版本(实体 + 修订,成对):带了就与库里的当前版本比,别人刚改过
 *    409 scheme_revision_conflict —— 预览的不再是「调用方以为的那个方案」;
 *  - 执行配置的两个键**不带**:后端按「请求显式 > 项目默认」自己定。 */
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
  return {
    scenarioId,
    schemeId: scheme.schemeId,
    serviceBindings: {},
    ...(args.credentialSource ? { credentialSource: args.credentialSource } : {}),
    ...execChoiceToRequest(args.execChoice ?? '', args.entries),
    ...(args.participantOverrides?.length ? { participantOverrides: args.participantOverrides } : {}),
    ...selectedVersion(scheme),
  }
}

// ── 身份来源的文字 ─────────────────────────────────────────────────

/** 「身份与映射实际来自哪一套执行配置」(页面稿 P10:未绑定显示真实来源,
 *  无可继承项时标明未指定)。措辞与 utils/run-precheck.effectiveConfigLabel
 *  同一套(跟随项目默认 · X / 我的配置 · X)。
 *  - 还没解析到返回空串(调用方显示「解析中」,不能先说一个可能错的);
 *  - 预览回了但没有生效的行(项目没有默认配置)→ 未指定。 */
export function execSourceText(args: {
  pinnedId?: number | null
  effective: Pick<EffectiveConfigPreview, 'execConfigId' | 'execConfigSource'> | null
  nameOf: (id: number) => string
}): string {
  const { effective, nameOf } = args
  if (!effective) return ''
  const id = effective.execConfigId ?? null
  if (id == null) return '未指定(项目没有默认配置)'
  switch (effective.execConfigSource) {
    case 'project_default': return `跟随项目默认 · ${nameOf(id)}`
    case 'personal': return `我的配置 · ${nameOf(id)}`
    case 'project': return `项目配置 · ${nameOf(id)}`
    default: return `执行配置 · ${nameOf(id)}`
  }
}

// ── 另存为方案:会带过去的字段 ─────────────────────────────────────

export interface CarryOverItem {
  label: string
  value: string
}

/** 另存为方案时随副本带过去的内容(页面稿 P10:明确列出将保存的字段)。
 *  方案只保存这些 —— 不含凭证与令牌,也不含运行弹窗 / 画布里「仅本次使用」
 *  的临时调整(那是请求级的,方案没有这个字段;解析稿 §1「临时调整不进入
 *  自动保存」)。名字由调用方给。批 2(0086)起恒三样 —— 旧人员绑定随方案
 *  旧绑定退役,无从带起。 */
export function schemeCarryOver(args: {
  scheme: SchemeV2
  execConfigNameOf?: (id: number) => string
  comboNameOf?: (id: number) => string
  mode?: 'fresh'
}): CarryOverItem[] {
  const { scheme: s } = args
  const o = s.options
  const stepTo = o?.step_to
  const runs = o?.n_runs ?? 1
  const parallel = o?.parallel ?? 1
  return [
    { label: '数据集', value: s.dataSetSelection.length ? `${s.dataSetSelection.length} 个` : '全量基线' },
    { label: '断言注入', value: s.injectionEntryIds.length ? `${s.injectionEntryIds.length} 条` : '无' },
    { label: '运行参数', value: `${stepTo != null ? `截断到第 ${stepTo} 步后` : '运行全部步骤'} · 每行 ${runs} 次 · 并发 ${parallel}` },
  ]
}

export type { ExecChoice }
