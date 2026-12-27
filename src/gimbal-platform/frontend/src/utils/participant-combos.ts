/**
 * participant-combos.ts — 参与者组合的纯函数(第四步第二片,2026-12-27;
 * 台账 §3.179;第三片抽出提交函数,§3.180)。组合管理页「参与者组合」那一代的
 * 编辑框行态、本地校验、请求体、列表筛选,以及「引用它的配置」的覆盖对照;
 * 新建参与者组合的提交(探测 → 复用 ∨ 创建)—— 组合管理页的面板与执行配置的
 * 「提取为组合」共用。
 *
 * 规则与后端 services/account_combo.py 的保存面同一口径:一个组合一个系统、
 * 一条一服务、每个服务的参与者映射非空、参与者键的字符集、条目限本服务已
 * 登记的。保存面仍由后端把关(跨系统 / 条目未登记 / 服务重复 …),这里只是
 * 先在页面上拦下说得清的那几种,并点名是哪一条。
 */
import { ApiError } from '@/api/httpError'
import type {
  AccountComboConfigRef, AccountComboCreateInput, AccountComboParticipantEntry,
  AccountComboRow, ComboProbeContext, ParticipantComboRow,
} from '@/api/accountCombos'
import type { SystemSubConfig } from '@/api/execConfigs'
import { PARTICIPANT_KEY_RE } from '@/utils/participants'

/** 编辑框的一行「参与者键 → 身份条目」 */
export interface PComboRow {
  key: string
  target: string
}

/** 编辑框的一条服务条目:一个基础服务 + 它的若干参与者行 */
export interface PComboEntry {
  service: string
  rows: PComboRow[]
}

export function pComboRow(key = '', target = ''): PComboRow {
  return { key, target }
}

/** 回包条目 → 编辑框行态(顺序原样:编辑时「没动过」的比对靠它) */
export function entriesToForm(entries: AccountComboParticipantEntry[]): PComboEntry[] {
  return entries.map((e) => ({
    service: e.service,
    rows: Object.entries(e.participants ?? {})
      .map(([key, target]) => pComboRow(key, String(target ?? ''))),
  }))
}

/** 行态 → 请求体:两栏都填的行才算;一条完整行都没有的服务不进请求体 */
export function formToEntries(form: PComboEntry[]): AccountComboParticipantEntry[] {
  const out: AccountComboParticipantEntry[] = []
  for (const e of form) {
    const service = e.service.trim()
    const participants: Record<string, string> = {}
    for (const r of e.rows) {
      const key = r.key.trim()
      const target = r.target.trim()
      if (service && key && target) participants[key] = target
    }
    if (service && Object.keys(participants).length) {
      out.push({ service, participants })
    }
  }
  return out
}

/** 本地校验(后端写闸同一规则的子集)→ 提示点名哪一条;'' = 没问题。
 *  两栏都没填的空行不算。 */
export function pComboFormError(form: PComboEntry[]): string {
  if (!form.length) return '至少要有一个服务的参与者映射'
  const seen = new Set<string>()
  for (const [i, e] of form.entries()) {
    const service = e.service.trim()
    const where = `第 ${i + 1} 条${service ? `「${service}」` : ''}`
    if (!service) return `${where}:还没选服务`
    if (seen.has(service)) return `服务「${service}」重复(一条一服务)`
    seen.add(service)
    const keys: string[] = []
    for (const r of e.rows) {
      const key = r.key.trim()
      const target = r.target.trim()
      if (!key && !target) continue
      if (!key || !target) {
        return `${where}里有没填完整的参与者(参与者键、身份条目都要填);补全,或删掉这一行`
      }
      if (!PARTICIPANT_KEY_RE.test(key)) {
        return `${where}的参与者键「${key}」须以字母开头,只含字母、数字、`
          + '下划线,1～32 位(不含连字符)'
      }
      keys.push(key)
    }
    if (!keys.length) return `${where}还没有参与者映射(至少一条)`
    const dup = [...new Set(keys.filter((k, n) => keys.indexOf(k) !== n))]
    if (dup.length) return `${where}里参与者键重复(${dup.join('、')})`
  }
  return ''
}

/** 列表的引用情况筛选 */
export type PComboRefFilter = 'all' | 'referenced' | 'unreferenced'

/** 列表筛选:搜索词(名称 / 系统 / 服务 / 参与者键 / 条目名,不分大小写)
 *  ∧ 引用情况;搜索词为空 = 只看引用情况 */
export function pComboMatches(
  row: ParticipantComboRow, query: string, ref: PComboRefFilter,
): boolean {
  const count = row.configReferenceCount ?? 0
  if (ref === 'referenced' && count <= 0) return false
  if (ref === 'unreferenced' && count > 0) return false
  const q = query.trim().toLowerCase()
  if (!q) return true
  const hay = [
    row.name, row.description ?? '', row.system ?? '',
    ...row.entries.flatMap((e) => [
      e.service,
      ...Object.entries(e.participants ?? {}).flatMap(([k, v]) => [k, v]),
    ]),
  ]
  return hay.some((h) => h.toLowerCase().includes(q))
}

/** 复制出来的名字:「X 副本」,总长截到 64(后端名称上限) */
export function pComboCopyName(name: string): string {
  const out = `${name} 副本`
  return out.length > 64 ? `${out.slice(0, 64)}` : out
}

/** 代次切换的落点:有参与者组合落参与者组合;只有原有组合落原有组合
 *  (老用户打开还是原样);都没有落参与者组合(新建入口在那一侧) */
export function landingGeneration(hasParticipant: boolean, hasLegacy: boolean):
  'participant' | 'legacy' {
  if (hasParticipant) return 'participant'
  if (hasLegacy) return 'legacy'
  return 'participant'
}

// ── 「影响」:引用这份组合的执行配置,与它们各自对这份组合的覆盖 ───────

/** 一套配置里对这份组合的覆盖:服务 → 被覆盖的参与者键 */
export interface ComboOverrideSpan {
  service: string
  keys: string[]
}

/** 引用这份组合的一套配置 + 它的覆盖(「影响」块的一行) */
export interface ComboImpactItem {
  configId: number
  configName: string
  /** 引用它的服务条目(组合详情接口给的) */
  services: string[]
  /** 它对这份组合的覆盖(按服务) */
  overrides: ComboOverrideSpan[]
  /** 这一套配置读取失败:覆盖情况未知(不拦保存,只是标出来) */
  failed: boolean
}

/** 「配置 × 服务 → 被覆盖的参与者键」(保存前确认按它点名) */
export interface ComboOverrideHit {
  configId: number
  configName: string
  service: string
  keys: string[]
}

/** 一套执行配置的行里,对这份组合的覆盖:服务 → 被覆盖的参与者键 */
export function overridesForCombo(
  systems: SystemSubConfig[] | undefined, comboId: number,
): ComboOverrideSpan[] {
  const out: ComboOverrideSpan[] = []
  for (const s of systems ?? []) {
    if (s.mode !== 'reference' || s.comboRef !== comboId) continue
    const keys = Object.keys(s.overrides ?? {})
    if (keys.length) out.push({ service: s.service, keys })
  }
  return out
}

/** 取影响时一批最多同时取几套(逐套要取整份配置;引用它的配置可能很多,
 *  一次全放出去会把后端打满,对话框也要等最慢的那个) */
export const IMPACT_CONCURRENCY = 6

/** 组合详情的引用清单 → 「影响」块的数据:逐套取执行配置行里的覆盖;取不到
 *  的那一套标 failed(其余照常),顺序与引用清单一致;分批取(每批
 *  IMPACT_CONCURRENCY 套) */
export async function loadComboImpact(
  configs: AccountComboConfigRef[], comboId: number,
  fetchSystems: (configId: number) => Promise<SystemSubConfig[]>,
): Promise<ComboImpactItem[]> {
  const one = async (c: AccountComboConfigRef): Promise<ComboImpactItem> => {
    const base = {
      configId: c.configId, configName: c.configName, services: [...c.services],
    }
    try {
      return {
        ...base, overrides: overridesForCombo(await fetchSystems(c.configId), comboId),
        failed: false,
      }
    } catch {
      return { ...base, overrides: [], failed: true }
    }
  }
  const out: ComboImpactItem[] = []
  for (let i = 0; i < configs.length; i += IMPACT_CONCURRENCY) {
    out.push(...await Promise.all(configs.slice(i, i + IMPACT_CONCURRENCY).map(one)))
  }
  return out
}

/** 这次改动有没有「删东西」:删了某个服务条目(或清空它的全部参与者),或删掉了
 *  某个参与者键。只增不减的改动不会让引用它的配置的覆盖失效 —— 引用情况读不到
 *  时,只有删了东西才按「未知」确认(自评审整改;台账 §3.182) */
export function comboEditRemoves(
  before: AccountComboParticipantEntry[], after: AccountComboParticipantEntry[],
): boolean {
  return before.some((b) => {
    const a = after.find((e) => e.service === b.service)
    if (!a) return true
    const now = new Set(Object.keys(a.participants ?? {}))
    return Object.keys(b.participants ?? {}).some((k) => !now.has(k))
  })
}

/** 影响块里的覆盖拍平成「配置 × 服务 → 键」 */
export function overrideHitsOf(items: ComboImpactItem[]): ComboOverrideHit[] {
  return items.flatMap((it) => it.overrides.map((o) => ({
    configId: it.configId, configName: it.configName,
    service: o.service, keys: [...o.keys],
  })))
}

/** 这次改动**删掉了**哪些参与者键、而哪些引用它的配置正覆盖着它们(保存前
 *  确认用;空 = 不必确认)。只看这次真的删掉的:改动之前组合里就没有的键
 *  (已经是孤立差异)不算在这次头上。 */
export function removedOverriddenKeys(
  before: AccountComboParticipantEntry[], after: AccountComboParticipantEntry[],
  hits: ComboOverrideHit[],
): ComboOverrideHit[] {
  const keysOf = (entries: AccountComboParticipantEntry[], service: string) =>
    new Set(Object.keys(entries.find((e) => e.service === service)?.participants ?? {}))
  return hits
    .map((h) => {
      const was = keysOf(before, h.service)
      const now = keysOf(after, h.service)
      return { ...h, keys: h.keys.filter((k) => was.has(k) && !now.has(k)) }
    })
    .filter((h) => h.keys.length > 0)
}

/** 这次改动**删掉了整个服务条目**(或清空了它的全部参与者),而引用这份组合的
 *  配置正在该服务上用它 —— 保存前点名:保存后那一条的参与者全部落缺口(运行
 *  时按未匹配拦下)。只看这次真的删掉的。 */
export function removedReferencedServices(
  before: AccountComboParticipantEntry[], after: AccountComboParticipantEntry[],
  configs: AccountComboConfigRef[],
): AccountComboConfigRef[] {
  const gone = new Set(before
    .filter((b) => {
      const a = after.find((e) => e.service === b.service)
      return !a || Object.keys(a.participants ?? {}).length === 0
    })
    .map((b) => b.service))
  if (!gone.size) return []
  return configs
    .map((c) => ({ ...c, services: c.services.filter((s) => gone.has(s)) }))
    .filter((c) => c.services.length > 0)
}

// ── 新建参与者组合的提交(探测 → 复用 ∨ 创建)──────────────────────
// 组合管理页的面板与执行配置的「提取为组合」共用同一纪律(第四步第三片起抽出来)。

/** 一份待建的参与者组合 */
export interface ParticipantComboDraft {
  name: string
  description?: string
  entries: AccountComboParticipantEntry[]
}

/** 提交要用的两个接口:调用方把 api client 的函数交进来(这里不牵 API 客户端) */
export interface ParticipantComboSubmitDeps {
  probe: (projectId: number, draft: {
    name: string; entries: AccountComboParticipantEntry[]; kind: 'participant'
  }) => Promise<ComboProbeContext>
  create: (projectId: number, body: AccountComboCreateInput) => Promise<AccountComboRow>
}

/** 提交的结果:成功 = 复用那一份或建了新的(带建成的行,调用方当场并进清单);
 *  不成功 = 四种可分派的原因 */
export type ParticipantComboSubmitOutcome =
  | { ok: true; reused: boolean; comboId: number; name: string; row?: AccountComboRow }
  /** 探测判定有不可保存的行(带探测结果:调用方把逐行诊断摆出来) */
  | { ok: false; kind: 'bad-entry'; message: string; probe: ComboProbeContext }
  /** 项目里已有同名组合但内容不同 —— 不得误复用 */
  | { ok: false; kind: 'name-conflict'; message: string; probe: ComboProbeContext }
  /** 探测请求本身失败 */
  | { ok: false; kind: 'probe-failed'; message: string }
  /** 创建被后端拒:message = 组合面的码对应的话(不是组合面的码 = null,交全局提示) */
  | { ok: false; kind: 'rejected'; message: string | null; error: unknown }

/** 新建参与者组合:恒先探测(草稿不落库)—— 有不可保存的行、或「同名不同内容」
 *  拦下;「同名同内容」直接复用那一份、不再建;再创建。``onPhase`` 在探测 /
 *  创建两段各报一次,调用方据此切按钮的忙碌态。 */
export async function submitParticipantCombo(
  projectId: number, draft: ParticipantComboDraft, deps: ParticipantComboSubmitDeps,
  onPhase?: (phase: 'probe' | 'create') => void,
): Promise<ParticipantComboSubmitOutcome> {
  const { name, entries } = draft
  onPhase?.('probe')
  let ctx: ComboProbeContext
  try {
    ctx = await deps.probe(projectId, { name, entries, kind: 'participant' })
  } catch (e) {
    return { ok: false, kind: 'probe-failed', message: (e as Error).message }
  }
  const bad = ctx.entries.find((d) => !d.ok)
  if (bad) {
    return {
      ok: false, kind: 'bad-entry', probe: ctx,
      message: `条目 ${bad.service}${bad.participantKey ? ` / 参与者 ${bad.participantKey}` : ''} → ${bad.alias} 不可保存:`
        + (bad.aliasRegistered ? '身份条目与本服务不同基,须同基础服务' : '身份条目未登记'),
    }
  }
  if (ctx.nameExists && !ctx.exactMatch) {
    return {
      ok: false, kind: 'name-conflict', probe: ctx,
      message: '项目内已有同名组合但内容不同 —— 不得复用;组合名称项目内唯一,请修改名称或内容',
    }
  }
  if (ctx.exactMatch && ctx.matchingComboId != null) {
    return { ok: true, reused: true, comboId: ctx.matchingComboId, name }
  }
  onPhase?.('create')
  try {
    const row = await deps.create(projectId, {
      name, description: draft.description, entries, kind: 'participant',
    })
    return { ok: true, reused: false, comboId: row.id, name: row.name, row }
  } catch (error) {
    return { ok: false, kind: 'rejected', message: participantComboWriteReject(error), error }
  }
}

/** 组合写闸的码 → 给用户的话;null = 不是组合面的码(交全局错误提示)。 */
export function participantComboWriteReject(e: unknown): string | null {
  if (!(e instanceof ApiError)) return null
  if (e.hasCode('account_combo_name_exists')) return '组合名称项目内唯一,请改名'
  const what = e.message || '请求被拒绝'
  if (e.hasCode('account_combo_entry_invalid')) return what
  if (e.hasCode('account_combo_cross_system')) return what
  if (e.hasCode('participant_key_invalid')) return what
  if (e.hasCode('slot_alias_unknown')) return what
  if (e.hasCode('slot_alias_mismatch')) return what
  return null
}
