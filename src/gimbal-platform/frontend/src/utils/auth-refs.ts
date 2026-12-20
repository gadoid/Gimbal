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
 */
import type { StepView } from '@/types/plate'

const AUTH_RE = /\$\{\s*auth\.([A-Za-z0-9_-]+)(?:\.[A-Za-z0-9_.-]+)?\s*\}/g

/** 任意值(递归扫字符串)里被引用的 auth 名字,保持出现序去重 */
export function authRefsOf(value: unknown): string[] {
  const out: string[] = []
  const walk = (node: unknown): void => {
    if (typeof node === 'string') {
      for (const m of node.matchAll(AUTH_RE)) {
        if (!out.includes(m[1])) out.push(m[1])
      }
    } else if (Array.isArray(node)) {
      for (const v of node) walk(v)
    } else if (node !== null && typeof node === 'object') {
      for (const v of Object.values(node as Record<string, unknown>)) walk(v)
    }
  }
  walk(value)
  return out
}

/** 一个步骤声明的身份引用(模板 ∪ call.user 直引) */
export function stepAuthRefs(step: StepView | null | undefined): string[] {
  const out = authRefsOf(step)
  const user = (step as unknown as { call?: { user?: unknown } } | null)?.call?.user
  if (user && !out.includes(String(user))) out.push(String(user))
  return out
}
