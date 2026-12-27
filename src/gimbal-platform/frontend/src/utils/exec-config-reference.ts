/**
 * exec-config-reference.ts — 执行配置「引用参与者组合」的纯函数(第四步第三片,
 * 2026-12-27;台账 §3.180)。共用编辑器 ParticipantsSourceBlock、另存为个人
 * 配置的展开、提取为组合的缺省名都靠它。
 *
 * 口径与后端同一道(services/account_combo.py 的 validate_combo_references /
 * resolve_reference):引用条目 = ``mode: reference`` + ``comboRef``(+ 与组合的
 * 差异 ``overrides``),不带 ``participants``;生效映射 = 组合在该服务上的
 * 参与者映射 ∪ 有效覆盖;孤立的覆盖(组合里已经没有这个参与者)不并、失败
 * 关闭;只有项目配置能引用本项目的参与者组合。
 */
import type { ParticipantComboRow } from '@/api/accountCombos'
import type { SystemSubConfig } from '@/api/execConfigs'

/** 组合在本服务上的参与者映射(继承值)。组合不在清单里(已删 / 别的项目 /
 *  不再是参与者组合)或没有这个服务的条目 = null。 */
export function inheritedOf(
  combo: ParticipantComboRow | null | undefined, service: string,
): Record<string, string> | null {
  if (!combo || combo.kind !== 'participant') return null
  const hit = combo.entries.find((e) => e.service === service)
  return hit ? { ...hit.participants } : null
}

/** 本项目里含这个服务条目的参与者组合(可引用的候选),按名称排(码位序,
 *  不依赖运行环境的排序规则)。 */
export function combosForService(
  combos: ParticipantComboRow[], service: string,
): ParticipantComboRow[] {
  return combos
    .filter((c) => inheritedOf(c, service) !== null)
    .sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0))
}

export type RefItemState = 'inherited' | 'overridden' | 'orphaned'

/** 引用块的一行:参与者键、组合里的值、本配置的覆盖 */
export interface RefItem {
  key: string
  /** 组合里的值;'' = 组合里没有这个参与者(孤立)或组合不可用 */
  inherited: string | null
  override: string | null
  state: RefItemState
}

/** 继承映射 × 覆盖 → 展示行:组合里声明的参与者按组合顺序在前(继承 /
 *  已覆盖),其后是孤立的覆盖键。组合不可用时覆盖全部按孤立处理(运行时
 *  整个条目不生效)。 */
export function refItems(
  inherited: Record<string, string> | null, overrides: Record<string, string>,
): RefItem[] {
  if (inherited === null) {
    return Object.entries(overrides).map(([key, override]) =>
      ({ key, inherited: null, override, state: 'orphaned' }))
  }
  const out: RefItem[] = Object.entries(inherited).map(([key, value]) => {
    const override = overrides[key]
    return override !== undefined
      ? { key, inherited: value, override, state: 'overridden' }
      : { key, inherited: value, override: null, state: 'inherited' }
  })
  for (const [key, override] of Object.entries(overrides)) {
    if (!(key in inherited)) out.push({ key, inherited: null, override, state: 'orphaned' })
  }
  return out
}

/** 生效映射 = 组合映射 ∪ 有效覆盖;孤立的覆盖不并(与后端 resolve_reference
 *  同口径)。组合不可用 = 空映射。 */
export function effectiveMappingOf(
  inherited: Record<string, string> | null, overrides: Record<string, string>,
): Record<string, string> {
  if (inherited === null) return {}
  const out: Record<string, string> = { ...inherited }
  for (const [key, override] of Object.entries(overrides)) {
    if (key in inherited) out[key] = override
  }
  return out
}

/** 切换前对比的结果(直接 → 引用 / 换组合) */
export interface SwitchPlan {
  /** 相同:不写覆盖 */
  same: string[]
  /** 冲突:留作本配置的覆盖(生效映射不变) */
  kept: Array<{ key: string; mine: string; combo: string }>
  /** 仅本配置有的参与者:引用模式下留不住(覆盖只能针对组合里声明的参与者) */
  lost: string[]
  /** 仅组合有的参与者:切换后新增的映射 */
  added: string[]
  /** 切换后要写的覆盖(= 冲突项,保留本配置的值) */
  overrides: Record<string, string>
}

/** 切换前对比:拿这一条当前的映射(直接配置的,或换组合时的生效映射)与新
 *  组合的继承映射比 —— 会失去的和新增的都点名,冲突不静默丢失。 */
export function planSwitchToReference(
  current: Record<string, string>, inherited: Record<string, string>,
): SwitchPlan {
  const plan: SwitchPlan = { same: [], kept: [], lost: [], added: [], overrides: {} }
  for (const [key, mine] of Object.entries(current)) {
    if (!(key in inherited)) plan.lost.push(key)
    else if (inherited[key] === mine) plan.same.push(key)
    else {
      plan.kept.push({ key, mine, combo: inherited[key] })
      plan.overrides[key] = mine
    }
  }
  for (const key of Object.keys(inherited)) {
    if (!(key in current)) plan.added.push(key)
  }
  return plan
}

/** 引用条目进请求体的键 */
export interface ReferenceKeys {
  mode: 'reference'
  comboRef: number
  overrides?: Record<string, string>
}

/** 引用条目的三个键:空覆盖不带 ``overrides`` 键(与后端存储 / 回包的形状
 *  一致 —— 没动过的引用条目回写后与装载时逐字相同)。 */
export function referenceKeys(
  comboRef: number, overrides: Record<string, string>,
): ReferenceKeys {
  const keys = Object.keys(overrides)
  return keys.length
    ? { mode: 'reference', comboRef, overrides: { ...overrides } }
    : { mode: 'reference', comboRef }
}

/** 参与者组合清单的装载状态 */
export type CombosState = 'loading' | 'error' | 'ready'

/** 引用条目的本地校验(后端写闸同一规则的子集:选了组合、组合在、组合含本
 *  服务、覆盖不是孤立的)→ 点名第几个条目;'' = 没问题。清单没取到(loading
 *  / error)时只查「选没选组合」—— 其余由后端把关。 */
export function referenceEntryError(
  row: { service: string; comboRef: number; overrides: Record<string, string> },
  combos: ParticipantComboRow[], state: CombosState, position: number,
): string {
  const where = `第 ${position} 个服务条目`
  if (!(row.comboRef > 0)) return `${where}选了「引用参与者组合」,但还没选组合`
  if (state !== 'ready') return ''
  const combo = combos.find((c) => c.id === row.comboRef)
  if (!combo) {
    return `${where}引用的参与者组合 #${row.comboRef} 不存在,或不是本项目的组合`
      + ' —— 改选其他组合,或解除引用'
  }
  const inherited = inheritedOf(combo, row.service)
  if (inherited === null) {
    return `${where}引用的组合「${combo.name}」没有服务 ${row.service} 的参与者映射`
      + ' —— 这一条运行时全部落缺口;改选其他组合,或解除引用'
  }
  const orphans = Object.keys(row.overrides).filter((k) => !(k in inherited))
  if (orphans.length) {
    return `${where}对参与者「${orphans.join('、')}」的覆盖已失效:组合「${combo.name}」`
      + `在服务 ${row.service} 上已经没有这些参与者 —— 删掉这些覆盖,或让组合加回`
  }
  return ''
}

/** 另存为个人配置:引用条目展开成直接配置。个人配置不能引用(组合归属于
 *  项目),另存 = 冻结一份独立副本 —— 内容取当前生效映射(组合映射 ∪ 有效
 *  覆盖),三个键去掉、其余键原样;直接条目不动。组合不可用(不在清单 /
 *  没有本服务)的条目留在 ``unusable`` 里、原样返回,调用方据此拦下。
 *
 *  ``adjust`` = 本次运行弹窗里的临时调整(服务 → 参与者键 → 身份条目):组合里
 *  没声明的参与者也留得住 —— 个人配置是直接配置,不受「覆盖只能针对组合里
 *  声明的参与者」的限制;运行时这一格由调整补上,冻结的副本也该有它(自评审
 *  整改,台账 §3.182)。底本里已失效的孤立覆盖照旧不并(运行时那一格本来就
 *  是缺口)。组合里有的键不在这里改(并进 overrides 是上游做的事)。 */
export function expandReferenceEntries(
  systems: SystemSubConfig[], combos: ParticipantComboRow[],
  adjust: Record<string, Record<string, string>> = {},
): { systems: SystemSubConfig[]; unusable: Array<{
  service: string; comboId: number; comboName: string }> } {
  const unusable: Array<{ service: string; comboId: number; comboName: string }> = []
  const out = systems.map((s) => {
    if (s.mode !== 'reference') return s
    const comboId = s.comboRef ?? 0
    const combo = combos.find((c) => c.id === comboId)
    const inherited = inheritedOf(combo, s.service)
    if (inherited === null) {
      unusable.push({
        service: s.service, comboId, comboName: combo?.name ?? `#${comboId}`,
      })
      return s
    }
    const { mode: _m, comboRef: _c, overrides: _o, participants: _p, ...rest } = s
    const merged = effectiveMappingOf(inherited, s.overrides ?? {})
    for (const [key, identity] of Object.entries(adjust[s.service] ?? {})) {
      if (!(key in inherited)) merged[key] = identity
    }
    return { ...rest, participants: merged }
  })
  return { systems: out, unusable }
}

/** 提取为组合的缺省名:「配置名 · 服务名」,总长截到 64(后端名称上限;
 *  超长时截配置名那一段,服务名保留)。 */
export function extractNameOf(configName: string, service: string): string {
  const suffix = ` · ${service}`
  const head = configName.trim()
  const room = 64 - suffix.length
  return room > 0 ? `${head.slice(0, room)}${suffix}` : `${head}${suffix}`.slice(0, 64)
}
