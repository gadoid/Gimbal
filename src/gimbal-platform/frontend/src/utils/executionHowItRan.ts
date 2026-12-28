/**
 * executionHowItRan —— 「当时如何执行」的纯函数(页面稿 P15;第五步 5-5)。
 *
 * 执行详情把 config_json 里的生效配置、凭证池、换用表、carry 覆盖与删除、
 * 圈定集、请求级临时调整藏在 RECIPE_HIDDEN_KEYS 里(机器面键不上执行信息的
 * 列表)。这些是「这次按哪份配置、谁的凭证跑的」的答案,数据早已落库;这里
 * 把它们翻译成带标签的几行,另成一块展示。
 *
 * 「未记录」的口径(页面稿 P15 约束:旧记录缺字段写「未记录」,不拿现值补
 * 历史):execSlotMap 这个键是新派发段必写的 —— 有它,同一代的 execCarry*
 * / execCircledAliases 缺键或空就是「无」;没有它,这一行是旧记录,那几项
 * 一律「未记录」。凭证来源缺键 = 个人池(项目池只在用到时写键,个人池从没有
 * 另写一个键),这是写入方的约定,不是拿现值补。
 *
 * 配置名是现名(按 id 读配置列表);id 才是记录的事实,界面用 title 说明。
 */
import type { Execution } from '@/api/executions'
import type { ExecConfigRow } from '@/api/execConfigs'
import { effectiveConfigLabel } from '@/utils/run-precheck'
import { valueJson } from '@/utils/value-display'

export type ExecutionConfig = NonNullable<Execution['config']>

export interface HowItRanRow {
  /** 稳定键(testid / 用例锚) */
  key: string
  label: string
  value: string
  /** 假 = 这条执行没有记录这一项(旧记录)—— 界面写「未记录」并置灰 */
  recorded: boolean
}

/** 生效配置由谁定(Q04)→ 中文;认不出的原样回显 */
export const EXEC_CONFIG_SOURCE_TEXT: Record<string, string> = {
  scheme: '方案固定',
  personal: '指定个人配置',
  project: '指定项目配置',
  project_default: '项目默认',
}

const UNRECORDED = '未记录'

function has(cfg: ExecutionConfig, key: string): boolean {
  return Object.prototype.hasOwnProperty.call(cfg, key)
}

function isEmpty(v: unknown): boolean {
  if (v === null || v === undefined) return true
  if (Array.isArray(v)) return v.length === 0
  if (typeof v === 'object') return Object.keys(v as object).length === 0
  return false
}

/** 配置终值这一代有没有记(execSlotMap 是新派发段的必写键) */
export function execTerminalRecorded(cfg: ExecutionConfig | undefined): boolean {
  return !!cfg && has(cfg, 'execSlotMap')
}

function slotMapText(slotMap: Record<string, unknown> | undefined): string {
  const pairs = Object.entries(slotMap ?? {}).map(([alias, entry]) => `${alias} → ${String(entry)}`)
  return pairs.length ? pairs.join('；') : '无'
}

/** carry 覆盖 / 删除:{服务: {字段: 值}} 两层的按「服务.字段 = 值」列,其余紧凑 JSON */
function carryText(obj: Record<string, unknown> | null | undefined): string {
  if (isEmpty(obj)) return '无'
  const parts: string[] = []
  for (const [svc, fields] of Object.entries(obj ?? {})) {
    if (fields && typeof fields === 'object' && !Array.isArray(fields)) {
      for (const [field, value] of Object.entries(fields as Record<string, unknown>)) {
        parts.push(`${svc}.${field} = ${typeof value === 'object' ? valueJson(value) : String(value)}`)
      }
    } else {
      parts.push(`${svc} = ${typeof fields === 'object' ? valueJson(fields) : String(fields)}`)
    }
  }
  return parts.join('；')
}

function overridesText(rows: ExecutionConfig['participantOverrides']): string {
  if (!rows || !rows.length) return '无'
  return rows
    .map((r) => {
      const origin = r.originalIdentity ? `原 ${r.originalIdentity}` : '原为缺口'
      return `${r.display} → ${r.identity}(${origin})`
    })
    .join('；')
}

/** 「当时如何执行」的几行(顺序即界面顺序) */
export function howItRanRows(
  config: ExecutionConfig | undefined,
  execRows: ExecConfigRow[] = [],
): HowItRanRow[] {
  const cfg = config ?? {}
  const terminal = execTerminalRecorded(cfg)
  const rows: HowItRanRow[] = []

  // 生效配置:由谁定 + 哪一行(现名)
  let configValue = UNRECORDED
  if (terminal) {
    const id = cfg.execConfigId
    if (id == null) configValue = '不带执行配置'
    else {
      const source = cfg.execConfigSource
      configValue = source
        ? effectiveConfigLabel(source, id, execRows)
        : `配置 #${id}`
    }
  }
  rows.push({ key: 'execConfig', label: '生效配置', value: configValue, recorded: terminal })

  // 凭证池:缺键 = 个人池(写入方约定)
  rows.push({
    key: 'credentialPool',
    label: '凭证池',
    value: cfg.credentialSource === 'project'
      ? `项目凭证池 · 项目 #${cfg.credentialProjectId ?? UNRECORDED}`
      : '个人凭证池',
    recorded: true,
  })

  rows.push({
    key: 'slotMap', label: '换用表',
    value: terminal ? slotMapText(cfg.execSlotMap) : UNRECORDED,
    recorded: terminal,
  })
  rows.push({
    key: 'carryOverrides', label: 'carry 覆盖',
    value: terminal ? carryText(cfg.execCarryOverrides) : UNRECORDED,
    recorded: terminal,
  })
  rows.push({
    key: 'carryRemovals', label: 'carry 删除',
    value: terminal ? carryText(cfg.execCarryRemovals ?? undefined) : UNRECORDED,
    recorded: terminal,
  })
  rows.push({
    key: 'circled', label: '圈定集',
    value: terminal
      ? (cfg.execCircledAliases?.length ? cfg.execCircledAliases.join('、') : '无')
      : UNRECORDED,
    recorded: terminal,
  })
  // 请求级临时调整:有才写键 —— 缺键 = 没有
  rows.push({
    key: 'participantOverrides', label: '请求级临时调整',
    value: overridesText(cfg.participantOverrides), recorded: true,
  })
  // 引用的参与者组合:没有引用就不出这一行
  if (cfg.execComboRefs?.length) {
    rows.push({
      key: 'comboRefs', label: '引用的参与者组合',
      value: cfg.execComboRefs.map((r) => `${r.service} · 组合 #${r.comboId} @${r.revision}`).join('；'),
      recorded: true,
    })
  }
  return rows
}
