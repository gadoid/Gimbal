/**
 * config-candidates.ts — 从当前执行配置提取「参与者 × 服务」的候选(改造计划
 * S07;收敛稿 §2.2 第 2～3 条;台账 §3.198)。
 *
 * 新建场景首存前就能按当前配置选人:候选 = 配置在这个服务上的生效参与者映射
 * 里的键(直接条目取 participants;引用条目 = 组合在该服务上的映射 ∪ 有效
 * 覆盖,与后端装载 `expand_combo_refs` 同一口径,判定在 utils/exec-config-reference)。
 * 只读配置与组合两份**已有**读面,不新增候选端点;读得到配置 = 读得到它的
 * 候选,拿它去执行另由后端的 use 面把关(services/exec_config.resolve_config_row)。
 *
 * 选中才写声明:页面拿候选的键走 withParticipantService,映射本身留在配置里、
 * 不复制进场景(「未使用的映射不入草稿」)。这里全是纯函数,不发请求。
 */
import type { ExecConfigRow, SystemSubConfig } from '@/api/execConfigs'
import type { ParticipantComboRow } from '@/api/accountCombos'
import type { ScenarioParticipant } from '@/types/plate'
import { effectiveMappingOf, inheritedOf } from '@/utils/exec-config-reference'
import { EXEC_CHOICE_FOLLOW, EXEC_CHOICE_PROJECT_DEFAULT } from '@/utils/run-precheck'
import type { ExecChoice } from '@/utils/run-precheck'
import { PARTICIPANT_KEY_RE } from '@/utils/participants'

export interface ConfigRows {
  personal?: ExecConfigRow[]
  project?: ExecConfigRow[]
}

/** 选择器的值 → 那一行配置:'' / project_default = **项目**默认行(跟随只看项目
 *  默认配置 —— 我的配置有默认也不算,后端不按个人默认解析);显式 = 两份清单里
 *  那一行(项目在前);项目没有默认 / 不在清单里 / 认不出 = null(没有候选)。 */
export function currentConfigOf(choice: ExecChoice, rows: ConfigRows = {}): ExecConfigRow | null {
  const project = rows.project ?? []
  const personal = rows.personal ?? []
  if (choice === EXEC_CHOICE_FOLLOW || choice === EXEC_CHOICE_PROJECT_DEFAULT) {
    return project.find((c) => c.isDefault) ?? null
  }
  const id = Number(choice)
  if (!Number.isInteger(id) || id <= 0) return null
  return project.find((c) => c.id === id) ?? personal.find((c) => c.id === id) ?? null
}

export type CandidateSource = 'direct' | 'inherited' | 'overridden'

/** 一个服务上的生效映射 + 每个键的来源。``unavailable`` = 这个服务上是引用条目、
 *  而组合读不到 / 不再是参与者组合(运行时整个条目不生效,候选列不出来 —— 页面
 *  如实说,不拿覆盖值顶上)。 */
export interface ServiceMapping {
  mapping: Record<string, string>
  sources: Record<string, CandidateSource>
  unavailable: boolean
}

function entryOf(row: ExecConfigRow, service: string): SystemSubConfig | undefined {
  return row.systems?.find((s) => s.service === service)
}

/** 一套配置在某个服务上的生效参与者映射(键 → 身份条目名);这个服务上没有
 *  条目 / 没有配置 = null。 */
export function mappingFor(
  row: ExecConfigRow | null | undefined,
  combos: ParticipantComboRow[] | null | undefined,
  service: string | null | undefined,
): ServiceMapping | null {
  if (!row || !service) return null
  const entry = entryOf(row, service)
  if (!entry) return null
  if (entry.mode !== 'reference') {
    const mapping = { ...(entry.participants ?? {}) }
    return {
      mapping,
      sources: Object.fromEntries(Object.keys(mapping).map((k) => [k, 'direct' as const])),
      unavailable: false,
    }
  }
  const combo = (combos ?? []).find((c) => c.id === entry.comboRef) ?? null
  const inherited = inheritedOf(combo, service)
  const overrides = entry.overrides ?? {}
  const mapping = effectiveMappingOf(inherited, overrides)
  const sources: Record<string, CandidateSource> = {}
  for (const key of Object.keys(mapping)) {
    sources[key] = inherited !== null && key in overrides ? 'overridden' : 'inherited'
  }
  return { mapping, sources, unavailable: inherited === null }
}

export interface ConfigCandidate {
  /** 参与者键 —— 配置里的键;写进场景声明用的就是它 */
  key: string
  /** 配置里这一格指向的身份条目名(只是展示;执行以配置为准) */
  identity: string
  source: CandidateSource
  /** 场景在**别的服务**上声明过这个键:选它 = 同一个人在本服务上复用 */
  declaredElsewhere: boolean
  /** 键合参与者键的形态(存量脏数据才不合;页面不让选) */
  keyOk: boolean
}

/** 候选:映射里的键逐个成一行,**去掉场景已在这个服务上声明的键**(它们已在
 *  「本场景已声明」里 —— 同一键只显示一次);保持映射里的顺序。 */
export function configCandidates(
  row: ExecConfigRow | null | undefined,
  combos: ParticipantComboRow[] | null | undefined,
  service: string | null | undefined,
  declared: ScenarioParticipant[] | null | undefined,
): { candidates: ConfigCandidate[]; unavailable: boolean } {
  const m = mappingFor(row, combos, service)
  if (!m) return { candidates: [], unavailable: false }
  const here = new Set((declared ?? []).filter((p) => service! in (p.services ?? {})).map((p) => p.key))
  const keysElsewhere = new Set((declared ?? []).filter((p) => !here.has(p.key)).map((p) => p.key))
  const candidates: ConfigCandidate[] = []
  for (const [key, identity] of Object.entries(m.mapping)) {
    if (here.has(key)) continue
    candidates.push({
      key, identity, source: m.sources[key] ?? 'direct',
      declaredElsewhere: keysElsewhere.has(key), keyOk: PARTICIPANT_KEY_RE.test(key),
    })
  }
  return { candidates, unavailable: m.unavailable }
}
