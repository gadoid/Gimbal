/**
 * step-executor.ts — 「执行人」的读 / 写 / 取数规则(第十七份评审 P1-01、P2-02;
 * 台账 §3.128)。
 *
 * 一个步骤里可以出现好几处身份引用(请求头、请求体、策略、call.user)。其中只有
 * 两处归「执行人」控件管:
 *   ① call.user(执行用户,直引);
 *   ② 值是**整条**身份模板的 Authorization(不分大小写;带首尾空白也算)。
 * 别处的引用有自己的业务用途(X-Extra 里带制单人的令牌、请求体里引用某个账号
 * 的 id……),控件不读也不删 —— 只在提示里列出来。
 *
 * 此前三个位置各判各的:下拉按「第一个命中的身份引用」显示、写只动 Authorization
 * 一行、取数又先读 call.user —— 于是选了参与者之后取数仍用旧的 call.user,选
 * 「未指定」也清不掉它。现在三处都走这一份:
 *   读  = stepExecutorOf(受管的几处恰好一个名字才是执行人;对不上 = conflict);
 *   写  = setStepExecutor(受管的几处先归一,再写新的;别处不动);
 *   取数 = 用执行人的名字(执行人是参与者 = 它的认证标签)。
 */
import type { ScenarioParticipant, StepView } from '@/types/plate'
import { authRefSitesOf, wholeAuthName, AUTH_REF_WHERE_LABEL, type AuthRefSite } from './auth-refs'
import { labelOwners } from './participants'

export type ExecutorKind = 'none' | 'participant' | 'direct' | 'conflict'

export interface StepExecutor {
  /** none = 受管的几处都没有身份;participant / direct = 恰好一个名字;
   *  conflict = 受管的几处对不上(call.user 与 Authorization 各说各的) */
  kind: ExecutorKind
  /** 执行人引用的名字(参与者 = 认证标签;direct = 条目名);none / conflict = null */
  name: string | null
  /** kind = participant 时:参与者键 */
  key: string | null
  /** conflict 时:受管的各处分别引用了什么(提示用) */
  conflict: string[]
  /** 不归执行人管的那几处身份引用 */
  extras: AuthRefSite[]
}

type Call = { user?: unknown; headers?: Record<string, unknown> } | null | undefined

function callOf(step: StepView | null | undefined): Call {
  return (step as unknown as { call?: Call } | null)?.call
}

/** 这一处身份引用归不归「执行人」管(call.user,或整条模板的 Authorization) */
export function isExecutorSite(site: AuthRefSite): boolean {
  return site.where === 'call.user'
    || (site.where === 'header' && site.header?.toLowerCase() === 'authorization' && site.whole)
}

/** 提示里的一格:「请求头 X-Extra → p-x-svc」;是参与者标签时带上参与者键 */
export function describeSite(site: AuthRefSite, participants?: ScenarioParticipant[] | null): string {
  const owner = labelOwners(participants).get(site.name)
  const who = owner ? `${site.name}(参与者「${owner.key}」)` : site.name
  const where = site.where === 'header' && site.header
    ? `请求头 ${site.header}` : AUTH_REF_WHERE_LABEL[site.where]
  return `${where} → ${who}`
}

/** 当前执行人。参与者标签与登记条目同名时按参与者显示(撞名另有黄警)。 */
export function stepExecutorOf(
  step: StepView | null | undefined,
  participants?: ScenarioParticipant[] | null,
): StepExecutor {
  const sites = authRefSitesOf(step)
  const managed = sites.filter(isExecutorSite)
  const names = [...new Set(managed.map((s) => s.name))]
  // 与受管身份同名的别处引用不是「另外的身份」(请求体里用制单人自己的 id)
  const extras = sites.filter((s) => !isExecutorSite(s) && !names.includes(s.name))
  if (names.length > 1) {
    return {
      kind: 'conflict', name: null, key: null,
      conflict: managed.map((s) => describeSite(s, participants)),
      extras,
    }
  }
  const name = names[0] ?? null
  const owner = name === null ? undefined : labelOwners(participants).get(name)
  return {
    kind: name === null ? 'none' : owner ? 'participant' : 'direct',
    name,
    key: owner?.key ?? null,
    conflict: [],
    extras,
  }
}

/**
 * 把这一步的执行人换成 name(null = 不带身份)。就地改。
 *
 * 受管的几处先归一:call.user 引用了别的名字 → 删;Authorization(不分大小写)
 * —— 要注入时既有的一并清(含手写的字面凭证,保证注入后只有一行;与「服务」
 * 下拉选中已登记条目同一口径),不注入时只清控件写的整条模板行(带首尾空白
 * 也算;手写的 'Bearer xxx'、'Bearer ${auth.x.token}' 不是注入痕迹,保留)。
 * 然后 name 还没有由 call.user 声明时写一行 Authorization。
 */
export function setStepExecutor(step: StepView | null | undefined, name: string | null): void {
  const call = callOf(step)
  if (!call) return
  const target = name || null
  if (call.user && call.user !== target) delete call.user
  const headers = call.headers as Record<string, unknown> | undefined
  if (headers) {
    for (const k of Object.keys(headers)) {
      if (k.toLowerCase() !== 'authorization') continue
      if (target || wholeAuthName(headers[k]) !== null) delete headers[k]
    }
  }
  if (target && !call.user) {
    ((call.headers ||= {}) as Record<string, unknown>).Authorization = '${auth.' + target + '.token}'
  }
}
