/**
 * participant-adjust —— 逐格调整的公共部分(改造计划 S09;收敛稿 §2.3;台账 §3.200)。
 *
 * 局部调整的最小单位是「参与者键 × 基础服务」:同一格用于第 05、06 步时两步
 * 一起变。抽屉(ParticipantAdjustDrawer)、另存弹窗(ExecConfigSaveAsDialog)、
 * 运行弹窗(RunConfigPanel)与画布调试条件(useComposerDebug)此前各写一份
 * 「并进 / 撤掉一格」「另存的底是哪一行」;这里收成一份纯函数,宿主只管
 * 自己的界面与请求 —— 规则只有一处:
 * - overrideOf / withoutOverride:同一「键 × 服务」只认一条(并进用
 *   utils/participants 的 withParticipantOverride);
 * - saveAsBaseOf:另存的底按同一条优先链 —— 解析出来的(预检 / 生效预览回包,
 *   最可靠)> 显式选的 > 方案固定 > 项目默认,与后端 load_choice 同一条;
 *   底是项目行(project / project_default)要标出来(个人入口读不到);
 * - saveAsPlanOf:抽屉里选中的那一格并进调整清单(其余照旧),连同底交给
 *   另存弹窗。另存不覆盖底、不切换、不改默认 —— 那是弹窗的事,这里只拼计划;
 * - adjustmentDiff:应用之前先看差异 —— 从哪一条改到哪一条、账户 / 环境变没变、
 *   用于哪几步。按条目比,不按账户(与行级冲突 participant_override_conflict
 *   同一口径);环境只在两边都知道且不同时才算变(标签混拼的前兆);
 * - carriedOverridesText:运行窗口里明确列出从调试条件带入的项(调试与本次
 *   提交隔离:带入的是一份副本,窗口里增删不回写调试那一份);
 * - overridesAtRisk / switchRiskMessage:切换执行配置前先看哪些调整会失效 —— 按
 *   新的选择试算一次,回包的圈外条目里有的才算;文案给确认弹窗
 *   (流程在 composables/useExecSwitchGuard:确认才切并清掉,取消保持原值)。
 */
import type { ParticipantCandidate, ParticipantOverride } from '@/api/runs'
import type { PrecheckResult } from '@/api/scenario-composer'
import { participantUsedBy, withParticipantOverride } from '@/utils/participants'

export function overrideOf(
  list: readonly ParticipantOverride[], key: string, service: string,
): ParticipantOverride | undefined {
  return list.find((o) => o.key === key && o.service === service)
}

export function withoutOverride(
  list: readonly ParticipantOverride[], key: string, service: string,
): ParticipantOverride[] {
  return list.filter((o) => !(o.key === key && o.service === service))
}

// ── 另存:底与计划 ────────────────────────────────────────────────────

/** 另存的底:哪一行、叫什么、是不是项目行 */
export interface SaveAsBase {
  id: number
  name: string
  /** 底是项目行(跟随项目默认 / 显式选了项目配置):个人入口读不到,弹窗走项目入口 */
  projectScope: boolean
}

/** 宿主知道的几处「解析出来的那一行」(预检回包、生效预览回包),按可靠程度排 */
export type ResolvedConfig = { id: number | null; source?: string | null } | null | undefined

export interface SaveAsBaseInput {
  /** 解析出来的(先取有值的那一个)> 下面三个 */
  resolved?: ReadonlyArray<ResolvedConfig>
  /** 选择器的值(execChoiceToRequest(...).execConfigId / 宿主 prop) */
  explicitId?: number | null
  /** 方案固定的那一行 */
  pinnedId?: number | null
  /** 项目默认行 */
  defaultId?: number | null
  /** 名字从这里查(个人 + 项目两份清单) */
  configs: ReadonlyArray<{ id: number; name: string }>
}

export function saveAsBaseOf(i: SaveAsBaseInput): SaveAsBase | null {
  const hit = (i.resolved ?? []).find((r) => r?.id != null)
  const id = hit?.id ?? i.explicitId ?? i.pinnedId ?? i.defaultId ?? null
  if (id == null) return null
  const source = hit?.source ?? null
  return {
    id,
    name: i.configs.find((c) => c.id === id)?.name ?? `配置 #${id}`,
    projectScope: source === 'project' || source === 'project_default',
  }
}

/** 宿主交给另存弹窗的计划:底 + 要并进去的调整清单(含抽屉里刚选的这一格) */
export interface SaveAsPlan {
  baseId: number
  baseName: string
  overrides: ParticipantOverride[]
  /** 场景所属的普通项目(没有 = null / 不传):底是项目行时走它的入口读 */
  projectId?: number | null
  /** 宿主已经知道底是项目配置时传 'project';不知道就不传,先按个人读 */
  baseScope?: 'project'
}

export function saveAsPlanOf(
  base: SaveAsBase, overrides: readonly ParticipantOverride[], cell: ParticipantOverride,
  projectId: number | null,
): SaveAsPlan {
  return {
    baseId: base.id,
    baseName: base.name,
    // 底可能是项目配置(跟随项目默认 / 显式选了项目配置):项目行在个人入口
    // 按不存在处理,弹窗按范围与场景所属项目走项目入口读
    ...(base.projectScope ? { baseScope: 'project' as const } : {}),
    projectId,
    overrides: withParticipantOverride([...overrides], cell),
  }
}

// ── 应用前先看差异 ────────────────────────────────────────────────────

export interface AdjustmentSide {
  identity: string | null
  account: string | null
  envId: number | null
}

export type AdjustmentChange = 'identity' | 'account' | 'env'

export interface AdjustmentDiff {
  from: AdjustmentSide
  to: AdjustmentSide
  /** 用于哪几步(「第 1、3 步」「前置、收尾」);都没有 = 空串 */
  usedBy: string
  /** 同一格被两处以上用到:一起变化 */
  shared: boolean
  changes: AdjustmentChange[]
}

/** 这一步(或前置 / 收尾)现在用的身份与账户 */
export interface AdjustmentCurrent {
  identity: string | null
  account?: string | null
  envId?: number | null
}

export function adjustmentDiff(
  p: { steps?: number[]; hooks?: Array<'setup' | 'teardown'> },
  current: AdjustmentCurrent | null,
  candidate: Pick<ParticipantCandidate, 'aliasName' | 'account'>,
): AdjustmentDiff {
  const from: AdjustmentSide = {
    identity: current?.identity ?? null,
    account: current?.account ?? null,
    envId: current?.envId ?? null,
  }
  const to: AdjustmentSide = {
    identity: candidate.aliasName,
    account: candidate.account?.username ?? null,
    envId: candidate.account?.envId ?? null,
  }
  const changes: AdjustmentChange[] = []
  if (from.identity !== to.identity) changes.push('identity')
  if (from.account !== to.account) changes.push('account')
  if (from.envId != null && to.envId != null && from.envId !== to.envId) changes.push('env')
  const uses = (p.steps?.length ?? 0) + (p.hooks?.length ?? 0)
  return { from, to, usedBy: participantUsedBy(p), shared: uses > 1, changes }
}

// ── 带入项 ────────────────────────────────────────────────────────────

/** 从调试条件带进运行窗口的调整,逐条「键 × 服务 → 条目」 */
export function carriedOverridesText(list: readonly ParticipantOverride[]): string {
  return list.map((o) => `${o.key} × ${o.service} → ${o.identity}`).join(';')
}

// ── 切换执行配置前:哪些调整会失效 ────────────────────────────────────

/** 试算回包里落在新配置圈定之外的调整(按条目比:调整的身份条目在 notCircled 里;
 *  基础配置自己映射出去的条目不在这里管)。没有回包 / 回包没有圈外条目 = 空;
 *  原清单不动 */
export function overridesAtRisk(
  result: Pick<PrecheckResult, 'notCircled'> | null | undefined,
  overrides: readonly ParticipantOverride[],
): ParticipantOverride[] {
  const out = result?.notCircled ?? []
  return out.length ? overrides.filter((o) => out.includes(o.identity)) : []
}

/** 确认弹窗的那一段话(弹窗不换行):切到哪一套、哪几项会失效、清掉后重新检查、
 *  取消保持原值;还有留下的调整另说一句 */
export function switchRiskMessage(
  nextName: string, risk: readonly ParticipantOverride[], kept: number,
): string {
  const n = risk.length
  return `切换到「${nextName}」后,这 ${n} 项临时调整会失效(新配置没有圈定这些身份条目):`
    + `${carriedOverridesText(risk)}。`
    + `切换会清掉这 ${n} 项并重新检查${kept > 0 ? `,其余 ${kept} 项调整保留` : ''};`
    + '取消则保持当前配置与全部调整。'
}
