/** consentBlocks — 订阅比对的组块小抄 → 人话(页面稿 P14;迁移 0085)。
 *  后端按组块各给一枚 sha256,身份类组块另给可读小抄(数据集首行 / 默认凭证
 *  命中 / 行级绑定只记摘要、不给值);这里把小抄压成一行短句,详情页两侧
 *  并列、确认弹窗顶部列「变了哪几项」。纯函数,不碰 API。 */

/** 一个组块某一侧的可读值:身份类组块是对象,触发周期是字符串,只记摘要的
 *  三块与「未记录 / 算不出」的那一侧是 null(线上类型在 api/integration) */
export type { ConsentReadValue } from '@/api/integration'
import type { ConsentReadValue } from '@/api/integration'

export type ConsentBlockKey =
  | 'scenario' | 'scheme' | 'scheme_identity' | 'target' | 'confirmation'
  | 'exec_config' | 'participants' | 'dataset_row' | 'cron' | 'base_urls'
  | 'alias_creds' | 'slot_bindings'

/** 只记摘要的组块(与后端 CONSENT_DIGEST_ONLY 同一份;两侧的值恒 null) */
export const CONSENT_DIGEST_ONLY_KEYS: ReadonlySet<string> = new Set([
  'dataset_row', 'alias_creds', 'slot_bindings',
])

/** 比对结论 → 文案与配色类(配色借详情页状态 pill 的 ip-* 那一套) */
export const CONSENT_STATE_TEXT: Record<string, { text: string; cls: string }> = {
  same: { text: '一致', cls: 'ip-ok' },
  changed: { text: '变了', cls: 'ip-bad' },
  unrecorded: { text: '未记录', cls: 'ip-mute' },
  unresolved: { text: '算不出', cls: 'ip-warn' },
}

const RESULT_POLICY_TEXT: Record<string, string> = {
  latest: '每次覆盖', on_change: '变化才写',
}

function ver(v: unknown): string {
  return v == null ? '' : ` v${String(v)}`
}

function record(v: ConsentReadValue): Record<string, unknown> {
  return typeof v === 'object' && v !== null ? v : {}
}

/** 组块小抄 → 一行短句。null = 那一侧没有可读值(只记摘要 / 未记录 / 算不出)。 */
export function describeConsentBlock(key: string, value: ConsentReadValue): string {
  if (CONSENT_DIGEST_ONLY_KEYS.has(key)) return '只记摘要'
  if (value == null) return '—'
  if (typeof value === 'string') return value
  const v = record(value)
  switch (key) {
    case 'scenario': {
      const plate = Object.entries(record(v.plate as ConsentReadValue))
        .map(([sys, rev]) => `${sys} ${String(rev)}`).join('、')
      return `${plate || '未标注版本'} · ${String(v.steps ?? 0)} 步`
    }
    case 'scheme': {
      const bindings = Object.entries(record(v.serviceBindings as ConsentReadValue))
        .map(([sys, b]) => `${sys}→${String(
          typeof b === 'object' && b !== null ? (b as { alias?: unknown }).alias ?? '—' : b)}`)
      const sets = (v.dataSetIds as unknown[] | undefined) ?? []
      return [
        bindings.length ? `绑定 ${bindings.join('、')}` : '',
        sets.length ? `数据集 ${sets.map(String).join('、')}` : '',
      ].filter(Boolean).join(' · ') || '按场景声明'
    }
    case 'scheme_identity': {
      const combo = record(v.combo as ConsentReadValue)
      const parts = [
        v.schemeUid ? `方案 ${String(v.schemeUid).slice(0, 8)}` : '',
        v.schemeRevision != null ? `修订 v${String(v.schemeRevision)}` : '',
        combo.name ? `组合 ${String(combo.name)}${ver(combo.revision)}` : '',
      ]
      return parts.filter(Boolean).join(' · ') || '无方案'
    }
    case 'target':
      return `模板 #${v.templateId != null ? String(v.templateId) : '—'}${ver(v.templateVersion)}`
    case 'confirmation': {
      const policy = RESULT_POLICY_TEXT[String(v.resultPolicy)] ?? String(v.resultPolicy ?? '')
      const choice = v.schemeChoice && v.schemeChoice !== 'default' ? ` · 方案 ${String(v.schemeChoice)}` : ''
      return `结果 ${policy}${choice}`
    }
    case 'exec_config':
      return v.name ? `${String(v.name)}${ver(v.revision)}` : '未绑定'
    case 'participants':
      return Object.entries(v).map(([k, x]) => `${k}→${String(x)}`).join('、') || '未声明'
    case 'base_urls':
      return Object.entries(v).map(([k, x]) => `${k}→${String(x)}`).join(';') || '按声明'
    default:
      return '只记摘要'
  }
}

/** 「变了」的一行:标签 + 两侧短句(确认弹窗顶部与详情页的变更清单共用) */
export function consentChangeLine(
  block: { label: string; confirmed: ConsentReadValue; current: ConsentReadValue },
  key: string,
): string {
  const from = describeConsentBlock(key, block.confirmed)
  const to = describeConsentBlock(key, block.current)
  return `${block.label}:${from} → ${to}`
}

/** 整份比对的结论一句话(详情页卡片的题头) */
export function consentHeadline(c: {
  recorded: boolean
  matches: boolean
  current: { resolvable: boolean } | null
  blocks: { state: string }[]
}): string {
  if (!c.current || !c.current.resolvable) return '当前条件算不出来(场景缺失或装载故障),稍后再看'
  if (!c.matches) {
    const n = c.blocks.filter((b) => b.state === 'changed').length
    return n ? `与上次确认相比有 ${n} 项变了,重新确认后才继续执行` : '当前条件与上次确认不一致,重新确认后才继续执行'
  }
  return c.recorded
    ? '当前条件与你确认的一致'
    : '与上次确认一致;这条订阅是旧版本确认的,没有分项记录,重新确认一次后会逐项记录'
}
