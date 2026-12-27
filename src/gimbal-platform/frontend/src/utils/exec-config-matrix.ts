/**
 * exec-config-matrix.ts — 执行配置「矩阵预览」的纯函数(第四步第四片,2026-12-27;
 * 台账 §3.181;页面稿 P05 操作表「切换矩阵」、优化点 8;需求稿 §2.1 的贯穿例子)。
 *
 * 矩阵是配置的视图,不另存一份。两层:
 *  · 映射层取编辑器里的**当前草稿**(含未保存改动):每个基础服务上「参与者 → 身份
 *    条目」的行,带 直接 / 继承 / 覆盖 / 覆盖已失效 —— 与引用块同一口径,判定复用
 *    utils/exec-config-reference.ts;引用不可用的几种(没选组合 / 组合不在清单 /
 *    组合没有本服务 / 失效的覆盖)进「共享资源的缺项」。
 *  · 场景层只在选了验证场景之后有:吃生效预览(POST /runs/preview,与执行同一道
 *    解析;验的是**已保存**的内容)的参与者行 → 每格 无需使用 / 已匹配 / 待匹配;
 *    场景用到、配置里没有的参与者与系统补进行列。
 *
 * 成表按「参与者 × 系统」:列 = 系统(主档里基础服务所属的系统;不在主档的服务
 * 自成一组),绑定按「参与者 × 基础服务」落 —— 一个系统多个基础服务时格内一行一个
 * (v0.6 已定)。
 */
import type { ParticipantComboRow } from '@/api/accountCombos'
import type { PreviewParticipant } from '@/api/runs'
import {
  inheritedOf, referenceEntryError, refItems, type CombosState,
} from '@/utils/exec-config-reference'
import { deriveBase } from '@/utils/service-alias'

/** 映射层一行的状态;orphaned = 覆盖已失效(组合里已经没有这个参与者,不进生效映射) */
export type MapState = 'direct' | 'inherited' | 'overridden' | 'orphaned'

/** 一行 = 一个基础服务上的「参与者 → 身份条目」 */
export interface MatrixLine {
  key: string
  identity: string
  state: MapState
}

/** 编辑器条目进矩阵的形状(与行态无关:视图按 sysRows 现算) */
export interface MatrixEntryInput {
  service: string
  /** 直接配置的 {参与者键: 身份条目}(两栏都填的) */
  direct: Record<string, string>
  /** 引用参与者组合(第三片):on = 来源选了引用 */
  ref: { on: boolean; comboId: number; overrides: Record<string, string> }
}

export type MatrixIssueKind = 'no-combo' | 'combo-missing' | 'no-service' | 'orphaned'

/** 共享资源的缺项(与保存前的本地校验同一道闸、同一句口径) */
export interface MatrixIssue {
  service: string
  kind: MatrixIssueKind
  message: string
}

export interface MatrixService {
  service: string
  lines: MatrixLine[]
  /** 引用的组合名;没引用 = null;引用了但名字取不到给 #id */
  refCombo: string | null
  /** 引用条目、组合清单没取到:继承的映射待定(行不出,什么都不判) */
  unknown: boolean
}

export interface MatrixSource {
  services: MatrixService[]
  issues: MatrixIssue[]
  /** 映射到的「参与者 × 基础服务」对数(生效的;失效的覆盖不算) */
  mappedCount: number
}

/** 编辑器条目 → 映射层。清单没取到(loading / error)时引用条目的行不出、不判问题 ——
 *  后端是闸;「没选组合」与清单无关,照样点出来。 */
export function matrixSourceOf(
  entries: MatrixEntryInput[], combos: ParticipantComboRow[], state: CombosState,
): MatrixSource {
  const services: MatrixService[] = []
  const issues: MatrixIssue[] = []
  let mappedCount = 0
  entries.forEach((e, idx) => {
    const service = e.service.trim()
    if (!service) return
    const out: MatrixService = { service, lines: [], refCombo: null, unknown: false }
    if (!e.ref.on) {
      for (const [key, identity] of Object.entries(e.direct)) {
        out.lines.push({ key, identity, state: 'direct' })
      }
    } else {
      const combo = combos.find((c) => c.id === e.ref.comboId)
      out.refCombo = e.ref.comboId > 0 ? (combo?.name ?? `#${e.ref.comboId}`) : null
      const inherited = state === 'ready' ? inheritedOf(combo, service) : undefined
      if (inherited === undefined) {
        out.unknown = true
      } else if (inherited !== null) {
        for (const it of refItems(inherited, e.ref.overrides)) {
          out.lines.push({
            key: it.key,
            identity: it.state === 'inherited' ? (it.inherited ?? '') : (it.override ?? ''),
            state: it.state,
          })
        }
      }
      const message = referenceEntryError(
        { service, comboRef: e.ref.comboId, overrides: e.ref.overrides }, combos, state, idx + 1)
      if (message) {
        const kind: MatrixIssueKind = !(e.ref.comboId > 0) ? 'no-combo'
          : state !== 'ready' ? 'combo-missing'
            : !combo ? 'combo-missing'
              : inherited === null ? 'no-service' : 'orphaned'
        issues.push({ service, kind, message })
      }
    }
    mappedCount += out.lines.filter((l) => l.state !== 'orphaned').length
    services.push(out)
  })
  return { services, issues, mappedCount }
}

export interface MatrixColumn {
  /** 系统名;不在主档的服务自成一组(键 = 服务名) */
  key: string
  name: string
  offCatalog: boolean
  /** 场景用到、配置里没有的系统 */
  fromScenario: boolean
  /** 这一列里有引用不可用的服务(没选组合 / 组合不在清单 / 组合没有本服务) */
  broken: boolean
  /** 这一列下的基础服务(配置里的在前,场景带进来的在后) */
  services: string[]
  /** 继承的映射待定的服务(组合清单没取到) */
  unknown: string[]
  index: number
}

/** 场景层的一格一条:场景在一个基础服务上用到了这一位参与者 */
export interface MatrixUse {
  service: string
  /** matched = 已保存的内容里解析到了条目;gap = 待匹配 */
  kind: 'matched' | 'gap'
  /** 已保存的内容里解析到的条目(缺口 = null) */
  identity: string | null
  steps: number[]
  hooks: NonNullable<PreviewParticipant['hooks']>
  /** 实际取到的账户(与运行弹窗同一口径);取不到 = null */
  account: string | null
  /** 缺口的原因(覆盖已失效 = 引用的组合里已经没有这个参与者) */
  reason?: 'override_orphaned'
  /** 草稿里这一格已经配了(与库里的不同 —— 保存后缺口才会消) */
  draftMapped: boolean
}

/** 格内的一段 = 映射层(草稿)里的一个基础服务。场景用到、草稿里没有的基础服务不成段
 *  (列的 services 里有它;格组件把它挂在后面,不另起映射行) */
export interface MatrixCellPart {
  service: string
  lines: MatrixLine[]
  unknown: boolean
}

export interface MatrixCell {
  parts: MatrixCellPart[]
  /** null = 没有验证场景;[] = 无需使用(场景声明了这位参与者,这个系统没有步骤用它) */
  uses: MatrixUse[] | null
}

export interface MatrixRow {
  key: string
  /** 显示名(场景带进来的才有;映射层只有键) */
  display: string
  /** 场景用到、配置里没有映射的参与者 */
  fromScenario: boolean
  cells: MatrixCell[]
}

/** 本次运行缺项(验证场景的缺口),带行列坐标 */
export interface MatrixGap {
  key: string
  display: string
  service: string
  row: number
  column: number
  use: MatrixUse
}

export interface ExecConfigMatrix {
  columns: MatrixColumn[]
  rows: MatrixRow[]
  /** 共 M 项:配置里映射到的「参与者 × 基础服务」对数(草稿) */
  mappedCount: number
  /** 使用 N 项:场景步骤引用到的对数(没验证 = 0) */
  usedCount: number
  gapCount: number
  gaps: MatrixGap[]
  validated: boolean
}

type SystemOf = (service: string) => string | null

/** 系统列的键与显示名:主档里有系统 → 系统;没有 → 服务自成一组 */
function columnOf(service: string, systemOf: SystemOf): { key: string; name: string; offCatalog: boolean } {
  const system = systemOf(service)?.trim()
  if (system) return { key: system, name: system, offCatalog: false }
  return { key: service, name: service, offCatalog: true }
}

const emptyCell = (): MatrixCell => ({ parts: [], uses: null })

/** 映射层 → 参与者 × 系统的表(没有场景层) */
export function buildMatrix(source: MatrixSource, systemOf: SystemOf): ExecConfigMatrix {
  const columns: MatrixColumn[] = []
  const colByKey = new Map<string, MatrixColumn>()
  const broken = new Set(source.issues.map((i) => i.service))
  for (const s of source.services) {
    const ident = columnOf(s.service, systemOf)
    let col = colByKey.get(ident.key)
    if (!col) {
      col = {
        ...ident, fromScenario: false, broken: false, services: [], unknown: [], index: columns.length,
      }
      colByKey.set(ident.key, col)
      columns.push(col)
    }
    if (!col.services.includes(s.service)) col.services.push(s.service)
    col.broken = col.broken || broken.has(s.service)
    if (s.unknown && !col.unknown.includes(s.service)) col.unknown.push(s.service)
  }
  // 行:各服务映射键按首次出现排序
  const keys: string[] = []
  for (const s of source.services) for (const l of s.lines) {
    if (!keys.includes(l.key)) keys.push(l.key)
  }
  const cellOf = (key: string, col: MatrixColumn): MatrixCell => ({
    parts: col.services.map((service) => {
      const entries = source.services.filter((s) => s.service === service)
      const lines: MatrixLine[] = []
      for (const s of entries) for (const l of s.lines) {
        if (l.key === key && !lines.some((x) => x.state === l.state && x.identity === l.identity)) {
          lines.push(l)
        }
      }
      return { service, lines, unknown: entries.some((s) => s.unknown) }
    }),
    uses: null,
  })
  const rows: MatrixRow[] = keys.map((key) => ({
    key, display: '', fromScenario: false, cells: columns.map((col) => cellOf(key, col)),
  }))
  return {
    columns, rows, mappedCount: source.mappedCount, usedCount: 0, gapCount: 0, gaps: [],
    validated: false,
  }
}

/** 场景层:验证场景的预览回包并进表。别名式的服务键折回基础服务(与解析同一口径);
 *  场景用到、配置里没有的系统补成列、参与者补成行。 */
export function applyScenario(
  base: ExecConfigMatrix, participants: PreviewParticipant[], systemOf: SystemOf,
  catalogNames: ReadonlySet<string>,
): ExecConfigMatrix {
  const columns = base.columns.map((c) => ({ ...c, services: [...c.services], unknown: [...c.unknown] }))
  const colOfService = new Map<string, MatrixColumn>()
  for (const c of columns) for (const s of c.services) colOfService.set(s, c)
  const colByKey = new Map(columns.map((c) => [c.key, c] as const))
  const rows = base.rows.map((r) => ({ ...r, cells: r.cells.map((x) => ({ ...x })) }))
  const rowByKey = new Map(rows.map((r) => [r.key, r] as const))
  const ensureColumn = (service: string): MatrixColumn => {
    const known = colOfService.get(service)
    if (known) return known
    const ident = columnOf(service, systemOf)
    let col = colByKey.get(ident.key)
    if (!col) {
      col = {
        ...ident, fromScenario: true, broken: false, services: [], unknown: [], index: columns.length,
      }
      colByKey.set(ident.key, col)
      columns.push(col)
      for (const r of rows) r.cells.push(emptyCell())
    }
    col.services.push(service)
    colOfService.set(service, col)
    return col
  }
  const ensureRow = (key: string, display: string): MatrixRow => {
    const known = rowByKey.get(key)
    if (known) {
      if (!known.display) known.display = display
      return known
    }
    const row: MatrixRow = { key, display, fromScenario: true, cells: columns.map(() => emptyCell()) }
    rowByKey.set(key, row)
    rows.push(row)
    return row
  }
  const gaps: MatrixGap[] = []
  let usedCount = 0
  for (const p of participants) {
    const service = deriveBase(p.service, catalogNames) ?? p.service
    const col = ensureColumn(service)
    const row = ensureRow(p.key, p.display)
    const cell = row.cells[col.index]
    const uses = cell.uses ?? (cell.uses = [])
    if (uses.some((u) => u.service === service)) continue   // 同一对只算一项
    const use: MatrixUse = {
      service,
      kind: p.identity ? 'matched' : 'gap',
      identity: p.identity || null,
      steps: [...(p.steps ?? [])],
      hooks: [...(p.hooks ?? [])],
      account: p.account?.username ?? null,
      ...(p.reason ? { reason: p.reason } : {}),
      draftMapped: cell.parts.some((part) => part.service === service
        && part.lines.some((l) => l.key === p.key && l.state !== 'orphaned')),
    }
    uses.push(use)
    usedCount += 1
    if (use.kind === 'gap') {
      gaps.push({
        key: p.key, display: p.display, service, row: rows.indexOf(row), column: col.index, use,
      })
    }
  }
  for (const r of rows) for (const c of r.cells) if (c.uses === null) c.uses = []
  return {
    columns, rows, mappedCount: base.mappedCount, usedCount, gapCount: gaps.length, gaps,
    validated: true,
  }
}

/** 窄屏(视口窄于 48rem = 768px)的初值:按参与者折叠;拿不到宽度(测试环境 / 旧浏览器)
 *  或够宽 → 表 */
export function foldInitial(viewportWidth: number | null): boolean {
  return viewportWidth != null && viewportWidth < 768
}
