/**
 * auth-refs.ts — 步骤声明的身份引用(后端 services/auth_ref_scan.step_auth_refs
 * 的前端镜像,映射来源第二步第二片,2026-12-20)。
 *
 * 一个步骤声明的身份 = 它所有字符串值里的 ${auth.<名字>…} 模板引用(headers /
 * path / body / strategy 一网打尽)+ call.user 直引。名字可以是登记的身份
 * 条目名,也可以是场景声明的参与者标签 —— 哪一种由调用方拿声明去判。
 *
 * 与 tpl-refs.parseTplRefs 的分工:那份给徽章逐个拆字段,这份只收名字,且
 * 正则与后端同式(允许 ${ auth.X } 这种带空白的写法 —— 后端认它,徽章不认)。
 *
 * 「执行人」只管其中两处(call.user、值是整条身份模板的 Authorization);读、写、
 * 取数都按同一份位置清单走 —— 见 step-executor.ts(第十七份评审 P1-01 / P2-02:
 * 此前读的是「第一个命中的身份引用」、写只动 Authorization、取数又先读 call.user,
 * 三处各判各的)。
 */
import type { StepView } from '@/types/plate'

const AUTH_RE = /\$\{\s*auth\.([A-Za-z0-9_-]+)(?:\.[A-Za-z0-9_.-]+)?\s*\}/g
/** 整个值就是一条身份模板(首尾空白不算):执行人控件写的就是这个形态 */
const WHOLE_AUTH_RE = /^\$\{\s*auth\.([A-Za-z0-9_-]+)(?:\.[A-Za-z0-9_.-]+)?\s*\}$/

/** 身份引用在哪一处(只有前两处归「执行人」管) */
export type AuthRefWhere = 'call.user' | 'header' | 'request' | 'strategy' | 'call' | 'other'

/** 提示里用的中文位置名 */
export const AUTH_REF_WHERE_LABEL: Record<AuthRefWhere, string> = {
  'call.user': '执行用户(call.user)',
  header: '请求头',
  request: '请求',
  strategy: '策略',
  call: '调用参数',
  other: '步骤',
}

export interface AuthRefSite {
  /** 被引用的身份名(登记条目名或参与者标签) */
  name: string
  where: AuthRefWhere
  /** where = 'header' 时:请求头名(原样大小写) */
  header?: string
  /** 整个值就是这一条模板、没有别的字面量 —— 'Bearer ${auth.x.token}' 不算(手写的) */
  whole: boolean
}

function whereOf(path: string[]): AuthRefWhere {
  if (path[0] === 'call') return path[1] === 'headers' ? 'header' : 'call'
  if (path[0] === 'request') return 'request'
  if (path[0] === 'strategy') return 'strategy'
  return 'other'
}

function collect(node: unknown, path: string[], out: AuthRefSite[]): void {
  if (typeof node === 'string') {
    for (const m of node.matchAll(AUTH_RE)) {
      out.push({
        name: m[1],
        where: whereOf(path),
        ...(path[0] === 'call' && path[1] === 'headers' ? { header: path[2] } : {}),
        whole: WHOLE_AUTH_RE.test(node.trim()),
      })
    }
  } else if (node !== null && typeof node === 'object') {
    for (const [k, v] of Object.entries(node as Record<string, unknown>)) collect(v, [...path, k], out)
  }
}

/** 值是整条身份模板(带首尾空白也算)时返回它引用的名字;否则 null ——
 *  执行人控件管的请求头即此形态 */
export function wholeAuthName(value: unknown): string | null {
  if (typeof value !== 'string') return null
  const m = value.trim().match(WHOLE_AUTH_RE)
  return m ? m[1] : null
}

/** 任意值(递归扫字符串)里被引用的 auth 名字,保持出现序去重 */
export function authRefsOf(value: unknown): string[] {
  const out: string[] = []
  for (const site of authRefSitesRaw(value)) {
    if (!out.includes(site.name)) out.push(site.name)
  }
  return out
}

function authRefSitesRaw(value: unknown): AuthRefSite[] {
  const out: AuthRefSite[] = []
  collect(value, [], out)
  return out
}

/** 一个步骤里每一处身份引用:模板引用按出现序,call.user 直引排在最后
 *  (后端 step_auth_refs 同口径) */
export function authRefSitesOf(step: StepView | null | undefined): AuthRefSite[] {
  const out = authRefSitesRaw(step)
  const user = (step as unknown as { call?: { user?: unknown } } | null)?.call?.user
  if (user) out.push({ name: String(user), where: 'call.user', whole: true })
  return out
}

/** 一个步骤声明的身份引用(模板 ∪ call.user 直引) */
export function stepAuthRefs(step: StepView | null | undefined): string[] {
  const out: string[] = []
  for (const site of authRefSitesOf(step)) {
    if (!out.includes(site.name)) out.push(site.name)
  }
  return out
}
