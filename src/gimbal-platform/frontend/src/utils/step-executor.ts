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
 *   取数 = 用执行人的名字(执行人是参与者 = 它的认证标签);
 *   选「直接身份」= directIdentityOf(只复用可用的直接身份;没有可用的不猜,
 *     没法确认的不下结论);
 *   异步操作回来要写受管的几处之前 = executorStampOf(等待期间这几处被手改过,
 *     就不再盖上去);
 *   参与者的标签与本步骤的服务对不对得上 = participantServiceMismatch(执行人的
 *   那一处)、wrongServiceRefs(步骤里每一处引用;对不上不取数 —— 第十八轮评审
 *   P1-01、P2-01,第十九轮评审 P2-01、P2-02,第二十轮评审 P2-02)。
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

/** 一个名字能不能当「直接身份」用(第十九轮评审 P2-02、第二十轮评审 P2-02):
 *  usable   = 已登记的身份条目,或待保存的身份草稿;
 *  dangling = 确认没有(没登记、也不是草稿);
 *  unknown  = 没法确认 —— 注册表没回来 / 没取到 / 被截断:没在取到的那一页里
 *             不等于没有,真实存在的条目不能因为这样被换掉。 */
export type DirectStatus = 'usable' | 'dangling' | 'unknown'

/** 选「直接身份」该用哪一个:
 *  use      = 沿用这一个;
 *  none     = 确认没有可用的直接身份;
 *  unknown  = 有没法确认的 —— 不下结论,调用面不改数据、把这些名字说出来
 *             (或先按名精确确认)。 */
export type DirectPick =
  | { kind: 'use'; name: string }
  | { kind: 'none' }
  | { kind: 'unknown'; names: string[] }

/** 用户选「直接身份」时该用哪一个(第十八轮评审 P1-01:此前把 call.user 一律
 *  当成直接身份沿用 —— 它也可以引用参与者标签,沿用等于「选了直接身份、留了
 *  参与者」;两处对不上时还会把真正的直接身份清掉)。
 *
 *  候选按序:
 *  ① 受管的几处里已有的**可用的直接身份** —— 引用的名字既不是参与者标签,
 *     状态又是 usable(由 ``statusOf`` 判):call.user 优先,其次整条模板的
 *     Authorization(按请求头顺序)—— 对不上时两边各留了一个,选「直接身份」
 *     就是留这一边;
 *  ② 步骤的服务本身是可用的身份条目(与「服务」下拉选中已登记条目同一口径);
 *  ③ 都没有 → none:**没有可用的直接身份** —— 调用面不改数据(既不清掉现在
 *     的执行人、也不落到「不带身份」),明说去「服务」里选登记条目。
 *
 *  受管位置上只要有**没法确认**的直接身份,就不下结论(第二十轮评审 P2-02):它
 *  可能正是「这一步已有的那一个」,越过它去用别的(比如服务本身的条目)等于把
 *  一个真实存在的身份换掉。悬空的引用(确认没有)不算可用的身份;哪一处是悬空
 *  的由 :func:`danglingDirectOf` 给调用面去说。 */
export function directIdentityOf(
  step: StepView | null | undefined,
  participants: ScenarioParticipant[] | null | undefined,
  service: string | null | undefined,
  statusOf: (name: string) => DirectStatus,
): DirectPick {
  const sites = managedDirectSites(step, participants)
  const unknown = sites.filter((s) => statusOf(s.name) === 'unknown')
  if (unknown.length) return { kind: 'unknown', names: unknown.map((s) => s.name) }
  const usable = sites.find((s) => statusOf(s.name) === 'usable')
  if (usable) return { kind: 'use', name: usable.name }
  if (service) {
    const st = statusOf(service)
    if (st === 'unknown') return { kind: 'unknown', names: [service] }
    if (st === 'usable') return { kind: 'use', name: service }
  }
  return { kind: 'none' }
}

/** 受管的几处里**悬空**的直接身份(确认没登记、也不是待保存的草稿):选「直接
 *  身份」时不会被沿用;调用面拿它在提示里点名,让用户重新选。没有 → null */
export function danglingDirectOf(
  step: StepView | null | undefined,
  participants: ScenarioParticipant[] | null | undefined,
  statusOf: (name: string) => DirectStatus,
): string | null {
  return managedDirectSites(step, participants).find((s) => statusOf(s.name) === 'dangling')?.name ?? null
}

/** 受管的几处里引用的名字不是参与者标签的那些,call.user 在前、整条模板的
 *  Authorization 按请求头顺序在后(选「直接身份」时的取舍次序) */
function managedDirectSites(
  step: StepView | null | undefined,
  participants: ScenarioParticipant[] | null | undefined,
): AuthRefSite[] {
  const owners = labelOwners(participants)
  const sites = authRefSitesOf(step).filter(isExecutorSite)
  return [...sites.filter((s) => s.where === 'call.user'), ...sites.filter((s) => s.where === 'header')]
    .filter((s) => !owners.has(s.name))
}

/** 步骤里引用的参与者标签中,不属于步骤所在服务的那些(第十九轮评审 P2-01)。
 *  标签 = 「参与者 × 服务」各一个:步骤换了服务、或手写的位置上写了别的服务上
 *  的那一个,保存面都会按 participant_service_mismatch 拒 —— 后端查的是步骤的
 *  **每一处**身份引用(``participants._check_steps``),这里是同口径:执行人受管
 *  的两处、别的请求头、请求体、策略里的引用都算。取数是否发,只看最终实际使用
 *  的那一个身份在不在里面(调用面判)。 */
export function wrongServiceRefs(
  step: StepView | null | undefined,
  participants: ScenarioParticipant[] | null | undefined,
  service: string | null | undefined,
): Array<{ site: AuthRefSite; label: string; service: string; here: string | null; key: string }> {
  const owners = labelOwners(participants)
  const out: Array<{ site: AuthRefSite; label: string; service: string; here: string | null; key: string }> = []
  for (const site of authRefSitesOf(step)) {
    const owner = owners.get(site.name)
    if (!owner) continue
    const here = participants?.find((p) => p.key === owner.key)?.services?.[service ?? '']
    if (here === site.name) continue
    out.push({ site, label: site.name, service: owner.service, here: here || null, key: owner.key })
  }
  return out
}

/** 执行人是参与者时,步骤引用的标签是不是「本步骤服务上」的那一个(第十八轮
 *  评审 P2-01)。标签 = 「参与者 × 服务」各一个:同一个参与者在别的服务上的标签
 *  是另一个名字,引用了那一个,保存面按 participant_service_mismatch 拒(后端
 *  participants._check_steps)—— 只看「它有没有在这个服务上声明」会漏掉这种。
 *
 *  对得上 → null;对不上 → { label: 步骤引用的标签, service: 那个标签所属的
 *  服务, here: 它在本步骤服务上的标签(没在这个服务上声明 = null)}。 */
export function participantServiceMismatch(
  ex: StepExecutor,
  participants: ScenarioParticipant[] | null | undefined,
  service: string | null | undefined,
): { label: string; service: string; here: string | null } | null {
  if (ex.kind !== 'participant' || !ex.key || !ex.name) return null
  const mine = participants?.find((p) => p.key === ex.key)
  if (!mine) return null
  const here = mine.services?.[service ?? '']
  if (here === ex.name) return null
  const owner = labelOwners(participants).get(ex.name)
  return { label: ex.name, service: owner?.service ?? '', here: here || null }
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

/** 受管几处的原值(发起一个异步操作时记下,回来要写这几处之前再比一次):call.user
 *  与各条 Authorization(不分大小写)的原值,连同请求头的先后次序。
 *
 * 等待期间用户手改了受管的身份(call.user、Authorization 的值,或增删、改名了一条
 * Authorization)、换了服务之后执行人随之变了 —— 早先那一下异步操作就不能再把
 * 它的结果盖上去:那是后来的选择(第二十二轮评审 P2-02)。别处的请求头不归执行人
 * 管,改了不影响。 */
export function executorStampOf(step: StepView | null | undefined): string {
  const call = callOf(step)
  const auth = call?.headers
    ? Object.entries(call.headers).filter(([k]) => k.toLowerCase() === 'authorization') : []
  return JSON.stringify([call?.user ?? null, auth])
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
