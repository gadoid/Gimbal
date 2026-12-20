/** 步骤的身份引用扫描(后端 services/auth_ref_scan.step_auth_refs 的前端镜像;
 * 映射来源第二步第二片;台账 §3.127)。 */
import { describe, it, expect } from 'vitest'
import { authRefsOf, stepAuthRefs } from '@/utils/auth-refs'
import type { StepView } from '@/types/plate'

describe('authRefsOf', () => {
  it('递归扫字符串:模板引用按出现序去重;别的域不算', () => {
    expect(authRefsOf({
      headers: { Authorization: '${auth.a.token}', 'X-Id': '${auth.a}' },
      body: { user: '${auth.b-b.username}', note: '${var.a} ${env.x}' },
      list: ['${auth.a.password}', { deep: '${auth.c_1.token}' }],
      n: 3, nil: null, b: true,
    })).toEqual(['a', 'b-b', 'c_1'])
  })

  it('后端认的写法都认:带空白、裸引用;字段段里的点 / 连字符不进名字', () => {
    expect(authRefsOf('${ auth.qa_1.token }')).toEqual(['qa_1'])
    expect(authRefsOf('${auth.X}')).toEqual(['X'])
    expect(authRefsOf('${auth.X.a.b-c}')).toEqual(['X'])
    expect(authRefsOf('${auth.x-y.token}')).toEqual(['x-y'])
  })

  it('不是引用的不算;空值安全', () => {
    expect(authRefsOf('auth.x.token ${author.x} ${AUTH.x} ${auth.}')).toEqual([])
    expect(authRefsOf(undefined)).toEqual([])
    expect(authRefsOf(null)).toEqual([])
    expect(authRefsOf(42)).toEqual([])
  })
})

describe('stepAuthRefs', () => {
  const step = (call: Record<string, unknown>, extra: Record<string, unknown> = {}) =>
    ({ kind: 'step', call, request: { body: {} }, strategy: [], ...extra }) as unknown as StepView

  it('模板 ∪ call.user 直引;直引排在模板之后,重复的不列两次', () => {
    expect(stepAuthRefs(step({
      service: 'fin.order', user: 'qa1',
      headers: { Authorization: '${auth.p-creator-fin-order.token}', 'X-A': '${auth.qa1.id}' },
    }))).toEqual(['p-creator-fin-order', 'qa1'])
    expect(stepAuthRefs(step({ service: 'fin.order', user: 'qa1' }))).toEqual(['qa1'])
  })

  it('策略里的引用也算;没有引用 = 空;空步骤安全', () => {
    expect(stepAuthRefs(step({ service: 's' }, {
      strategy: [{ kind: 'assertion', target: '${auth.checker.token}' }],
    }))).toEqual(['checker'])
    expect(stepAuthRefs(step({ service: 's' }))).toEqual([])
    expect(stepAuthRefs(null)).toEqual([])
    expect(stepAuthRefs(undefined)).toEqual([])
  })

  it('user 为空串 / 0 不算直引(后端 call.get("user") 的真值判断)', () => {
    expect(stepAuthRefs(step({ service: 's', user: '' }))).toEqual([])
  })
})
