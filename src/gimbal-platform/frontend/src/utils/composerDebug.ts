/**
 * composerDebug.ts — 编排页调试条件下的逐步骤结论(纯函数;第三步第三片 ·
 * 画布,页面稿 P07 / P08;台账 §3.154)。
 *
 * 画布顶部的调试条件(执行配置 / 凭证来源 / 调试期的临时调整)定了之后,每一步
 * 「用谁的身份、取得到账户吗、落在哪个环境、哪个地址」都从**生效预览**里读 ——
 * 预览与取数、发起走后端同一个解析入口,所以这里算出来的就是取数会用的那一
 * 个(取数旁显示)、「检查此步」列出来的那几项。
 *
 * 只读预览、不下结论替后端猜:预览还没有(没保存 / 读失败)就是「还不知道」,
 * 不显示成「没有缺项」。
 */
import type { EffectiveConfigPreview } from '@/api/runs'
import { PREVIEW_SOURCE_LABELS } from '@/api/runs'
import type { ScenarioParticipant, StepView } from '@/types/plate'
import { stepService } from '@/types/plate'
import { labelOwners, participantGapName } from './participants'

/** 色调:ok = 没问题;muted = 还不知道(没保存 / 预览里没有这一格);gap = 缺项
 *  (页内能补 / 能指路);bad = 不对,得去别处改 */
export type DebugTone = 'ok' | 'muted' | 'gap' | 'bad'

const TONE_RANK: Record<DebugTone, number> = { ok: 0, muted: 1, gap: 2, bad: 3 }

function worse(a: DebugTone, b: DebugTone): DebugTone {
  return TONE_RANK[b] > TONE_RANK[a] ? b : a
}

export interface DebugItem {
  tone: DebugTone
  text: string
}

/** 一步的调试条件下的结论 */
export interface StepDebugStatus {
  /** 最重那一项的色调 */
  tone: DebugTone
  items: DebugItem[]
  /** 执行人是本步骤服务上声明的参与者:能就地补齐 / 临时调整(抽屉的目标) */
  target: { key: string; service: string; label: string; display: string } | null
  /** 实际取用的身份条目(缺口 / 还不知道 = null) */
  identity: string | null
  /** 实际取到的账户(取不到 = null) */
  account: { username: string; envId: number | null } | null
  /** 身份由谁定:exec_config = 生效执行配置行的映射;request_override = 调试期
   *  的临时调整;direct = 步骤直引的条目;null = 还不知道 */
  source: 'exec_config' | 'request_override' | 'direct' | null
}

/** 已查字段的来源徽标(画布 vsBadgeBook 的展示形态):view + 取数时间,另带取数
 *  那一刻「将用谁」的小字,以及取数之后顶部换过调试条件的标记 */
export interface QueryBadge {
  view: string
  fetchedAt?: string
  source?: string
  changed?: boolean
}

/** 取数旁那一格小字:将用的环境与参与者 */
export interface QueryHint {
  text: string
  tone: DebugTone
  title: string
}

export interface StepDebugInput {
  step: StepView
  /** 0 起 */
  stepIndex: number
  participants: ScenarioParticipant[]
  /** 这一步实际点名的身份(与取数用的那一个同名:参与者的认证标签,或条目名);
   *  null = 没点名(取数按服务回退) */
  identity: string | null
  envNames: Record<number, string>
}

/** 环境的名字:有名用名;取不到降级为「环境 #id」;没有标签 = 环境未知 */
function envOf(envNames: Record<number, string>, id: number | null): string {
  return id == null ? '环境未知' : (envNames[id] ?? `环境 #${id}`)
}

/** 以「环境」开头的那一份(名字前补「环境」,降级与未知的写法本来就带) */
function envLead(envNames: Record<number, string>, id: number | null): string {
  const name = envOf(envNames, id)
  return name.startsWith('环境') ? name : `环境 ${name}`
}

/** 这一步在当前调试条件下的结论(读生效预览;preview 为 null = 还不知道) */
export function stepDebugStatus(
  input: StepDebugInput, preview: EffectiveConfigPreview | null,
): StepDebugStatus {
  const { step, identity, envNames } = input
  const svc = stepService(step)
  const owner = identity ? labelOwners(input.participants).get(identity) : undefined
  const display = owner
    ? (input.participants.find((p) => p.key === owner.key)?.display || owner.key)
    : ''
  const target = owner && svc && identity
    ? { key: owner.key, service: svc, label: identity, display }
    : null
  const out: StepDebugStatus = {
    tone: 'ok', items: [], target, identity: null, account: null, source: null,
  }
  const add = (tone: DebugTone, text: string) => {
    out.items.push({ tone, text })
    out.tone = worse(out.tone, tone)
  }
  if (!preview) {
    add('muted', '还没有生效预览 —— 场景保存后才能按当前的调试条件检查这一步')
    return out
  }

  // ── 身份与账户 ──
  if (owner && identity) {
    const row = preview.participants?.find((p) => p.label === identity)
    if (!row) {
      add('muted', `生效预览里还没有「${display}」这一格 —— 场景保存后重新检查`)
    } else if (!row.identity) {
      // 缺口:身份保持未知 —— 缺口不是「取用到谁」
      add('gap', `${participantGapName(row)} 未匹配身份条目 —— 所选执行配置里没有它的映射`)
    } else {
      out.identity = row.identity
      out.source = row.source === 'request_override' ? 'request_override' : 'exec_config'
      const temp = row.source === 'request_override'
        ? `(调试期临时指定${row.originalIdentity ? `,原 ${row.originalIdentity}` : ',原为缺口'})`
        : ''
      add('ok', `身份条目 ${row.identity}${temp}`)
      if (row.account) {
        out.account = { username: row.account.username, envId: row.account.envId }
        add('ok', `账户 ${row.account.username} · ${envOf(envNames, row.account.envId)}`)
      } else {
        add('gap', '取不到账户 —— 所选凭证池里没有这个条目引用的账户')
      }
    }
  } else if (identity) {
    const auth = preview.auths[identity]
    if (auth?.bindingId) {
      out.identity = identity
      out.source = 'direct'
      out.account = {
        username: auth.username ?? `账户 #${auth.bindingId}`, envId: auth.envId,
      }
      add('ok', `身份条目 ${identity}(步骤直引)`)
      add('ok', `账户 ${out.account.username} · ${envOf(envNames, auth.envId)}`)
    } else if (preview.missingAuths.includes(identity)) {
      add('gap', `身份条目 ${identity}:所选凭证池里取不到账户`)
      out.identity = identity
      out.source = 'direct'
    } else {
      add('muted', `生效预览里没有身份条目 ${identity} 这一行 —— 场景保存后重新检查`)
    }
  } else {
    add('muted', '这一步没有点名身份 —— 取数按服务的登记条目回退')
  }

  // ── 环境与地址(整个场景的那一份,与执行一样)──
  if (preview.env?.environmentId != null) {
    const by = PREVIEW_SOURCE_LABELS[preview.env.environmentSource ?? ''] ?? ''
    add('ok', `${envLead(envNames, preview.env.environmentId)}${by ? `(${by})` : ''}`)
  } else {
    add('bad', '环境定不下来 —— 身份条目的标签混拼,或整条标签链都没命中')
  }
  const url = svc ? preview.services[svc]?.url : null
  if (url) add('ok', `地址 ${url}`)
  else add('bad', `服务 ${svc || '(未选)'} 的地址未落点`)
  return out
}

/** 取数旁的小字:将用的环境与参与者。点不出将用谁(没点名身份)或还不知道时
 *  不出字 —— 不写一个可能错的上去 */
export function queryHintOf(status: StepDebugStatus, envNames: Record<number, string>): QueryHint | null {
  const { identity, account } = status
  if (!identity) return null
  const env = account ? envOf(envNames, account.envId) : '环境未知'
  const who = account ? account.username : '取不到账户'
  const by = status.source === 'request_override'
    ? '调试期临时指定'
    : status.source === 'exec_config' ? '执行配置的映射' : '步骤直引'
  return {
    text: `${env} · ${who}`,
    tone: account ? 'ok' : 'gap',
    title: `取数将用:环境 ${env} · 身份条目 ${identity}(${by})`
      + (account ? ` · 账户 ${account.username}` : ' · 所选凭证池里取不到账户'),
  }
}

/** 调试条件的指纹(取数操作的归属之一:变了,在途的操作与手里的候选就不算数)。
 *  调整按「键 × 服务」排序 —— 同一组调整换个先后是同一份条件 */
export function debugConditionsKey(c: {
  execChoice: string
  credentialSource: string
  overrides: ReadonlyArray<{ key: string; service: string; identity: string }>
}): string {
  return JSON.stringify([
    c.execChoice, c.credentialSource,
    [...c.overrides].sort((a, b) => (a.key + '|' + a.service).localeCompare(b.key + '|' + b.service)),
  ])
}
