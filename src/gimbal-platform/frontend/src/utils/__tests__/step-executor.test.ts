/** 「执行人」的读 / 写规则(第十七份评审 P1-01、P2-02;台账 §3.128):
 *  画布下拉显示的、取数用的、写回去的必须是同一个身份。 */
import { describe, it, expect } from 'vitest'
import {
  danglingDirectOf, describeSite, directIdentityOf, executorStampOf, isExecutorSite,
  participantServiceMismatch, setStepExecutor, stepExecutorOf, wrongServiceRefs, type DirectStatus,
} from '@/utils/step-executor'
import { authRefSitesOf, type AuthRefSite, type AuthRefWhere } from '@/utils/auth-refs'
import type { ScenarioParticipant, StepView } from '@/types/plate'

const PARTS: ScenarioParticipant[] = [
  { key: 'maker', display: '制单人',
    services: { 'fin.order': 'p-maker-fin-order', 'fin.audit': 'p-maker-fin-audit' } },
  { key: 'auditor', display: '审核人', services: { 'fin.order': 'p-auditor-fin-order' } },
]

function step(call: Record<string, unknown>, extra: Record<string, unknown> = {}): StepView {
  return {
    kind: 'step',
    call: { kind: 'call', protocol: 'http', service: 'fin.order', method: 'POST', path: '/x', headers: {}, ...call },
    request: { kind: 'request', body: {} }, strategy: [], ...extra,
  } as unknown as StepView
}
const headersOf = (s: StepView) => (s as unknown as { call: { headers?: Record<string, unknown> } }).call.headers
const userOf = (s: StepView) => (s as unknown as { call: { user?: unknown } }).call.user

describe('authRefSitesOf(位置清单)', () => {
  it('模板引用按出现序,标出在哪一处、是不是整条模板;call.user 排在最后', () => {
    const s = step({
      user: 'qa1',
      headers: { Authorization: '${auth.p-maker-fin-order.token}', 'X-Extra': 'Bearer ${auth.auditor1.token}' },
    }, { request: { body: { uid: '${auth.qa2.id}' } }, strategy: [{ target: '${auth.qa3.token}' }] })
    expect(authRefSitesOf(s)).toEqual([
      { name: 'p-maker-fin-order', where: 'header', header: 'Authorization', whole: true },
      { name: 'auditor1', where: 'header', header: 'X-Extra', whole: false },
      { name: 'qa2', where: 'request', whole: true },
      { name: 'qa3', where: 'strategy', whole: true },
      { name: 'qa1', where: 'call.user', whole: true },
    ])
  })

  it('带首尾空白的整条模板也算整条;首尾空白之外带一个字面量就不算', () => {
    expect(authRefSitesOf(step({ headers: { Authorization: '${ auth.p-maker-fin-order.token }' } }))[0].whole)
      .toBe(true)
    expect(authRefSitesOf(step({ headers: { Authorization: 'Bearer ${auth.qa1.token}' } }))[0].whole)
      .toBe(false)
    expect(authRefSitesOf(step({ path: '/o/${auth.qa1.id}' }))[0]).toMatchObject({ where: 'call' })
    expect(authRefSitesOf(null)).toEqual([])
  })

  it('归执行人管的只有 call.user 与整条模板的 Authorization(不分大小写)', () => {
    const site = (name: string, where: AuthRefWhere, header?: string, whole = true): AuthRefSite =>
      ({ name, where, ...(header ? { header } : {}), whole })
    expect(isExecutorSite(site('a', 'call.user'))).toBe(true)
    expect(isExecutorSite(site('a', 'header', 'Authorization'))).toBe(true)
    expect(isExecutorSite(site('a', 'header', 'authorization'))).toBe(true)
    expect(isExecutorSite(site('a', 'header', 'Authorization', false))).toBe(false)
    expect(isExecutorSite(site('a', 'header', 'X-Extra'))).toBe(false)
    expect(isExecutorSite(site('a', 'request', 'Authorization'))).toBe(false)
  })

  it('提示里的一格:位置 + 身份名;参与者标签带上参与者键', () => {
    const [x, u] = authRefSitesOf(step({ user: 'qa1', headers: { 'X-Extra': '${auth.p-auditor-fin-order.token}' } }))
    expect(describeSite(x, PARTS)).toBe('请求头 X-Extra → p-auditor-fin-order(参与者「auditor」)')
    expect(describeSite(u, PARTS)).toBe('执行用户(call.user) → qa1')
    expect(describeSite(x)).toBe('请求头 X-Extra → p-auditor-fin-order')
  })
})

describe('stepExecutorOf(读)', () => {
  it('受管的几处都没有身份 = none', () => {
    expect(stepExecutorOf(step({ headers: { 'X-Trace': 't' } }), PARTS))
      .toEqual({ kind: 'none', name: null, key: null, conflict: [], extras: [] })
  })

  it('恰好一个名字:参与者标签 → participant;登记条目名(请求头或 call.user)→ direct', () => {
    expect(stepExecutorOf(step({ headers: { Authorization: '${auth.p-maker-fin-order.token}' } }), PARTS))
      .toMatchObject({ kind: 'participant', name: 'p-maker-fin-order', key: 'maker' })
    expect(stepExecutorOf(step({ user: 'qa1' }), PARTS))
      .toMatchObject({ kind: 'direct', name: 'qa1', key: null })
    expect(stepExecutorOf(step({ headers: { authorization: '${auth.qa1.token}' } }), PARTS))
      .toMatchObject({ kind: 'direct', name: 'qa1' })
    // call.user 与 Authorization 是同一个名字:不是冲突
    expect(stepExecutorOf(step({ user: 'qa1', headers: { Authorization: '${auth.qa1.token}' } }), PARTS))
      .toMatchObject({ kind: 'direct', name: 'qa1', conflict: [] })
  })

  it('受管的几处对不上 = conflict:名字取 null,逐处列出(评审 P1-01 的残留态)', () => {
    const ex = stepExecutorOf(
      step({ user: 'query-qa', headers: { Authorization: '${auth.p-maker-fin-order.token}' } }), PARTS)
    expect(ex.kind).toBe('conflict')
    expect(ex.name).toBeNull()
    expect(ex.conflict).toEqual([
      '请求头 Authorization → p-maker-fin-order(参与者「maker」)',
      '执行用户(call.user) → query-qa',
    ])
  })

  it('别处的身份引用不参与判断,只列在 extras;与执行人同名的别处引用不算「另外的」(评审 P2-02 情况一)', () => {
    const ex = stepExecutorOf(step({
      headers: { Authorization: '${auth.p-auditor-fin-order.token}', 'X-Extra': '${auth.p-maker-fin-order.token}' },
    }, { request: { body: { own: '${auth.p-auditor-fin-order.id}', other: '${auth.qa9.username}' } } }), PARTS)
    expect(ex).toMatchObject({ kind: 'participant', name: 'p-auditor-fin-order', key: 'auditor' })
    expect(ex.extras.map((s) => [s.where, s.header ?? null, s.name])).toEqual([
      ['header', 'X-Extra', 'p-maker-fin-order'], ['request', null, 'qa9'],
    ])
  })

  it('带首尾空白的模板也是执行人(评审 P2-02 情况二);带字面量的手写凭证不归执行人管', () => {
    expect(stepExecutorOf(step({ headers: { Authorization: '${ auth.p-maker-fin-order.token }' } }), PARTS))
      .toMatchObject({ kind: 'participant', key: 'maker' })
    const hand = stepExecutorOf(step({ headers: { Authorization: 'Bearer ${auth.qa1.token}' } }), PARTS)
    expect(hand.kind).toBe('none')
    expect(hand.extras.map((s) => [s.header, s.whole])).toEqual([['Authorization', false]])
  })

  it('空步骤安全', () => {
    expect(stepExecutorOf(null, PARTS).kind).toBe('none')
    expect(stepExecutorOf(undefined).kind).toBe('none')
  })
})

describe('setStepExecutor(写)', () => {
  it('切到参与者:旧的执行用户(call.user)清掉,写参与者的标签(评审 P1-01)', () => {
    const s = step({ user: 'query-qa', headers: { 'X-Trace': 't1' } })
    setStepExecutor(s, 'p-maker-fin-order')
    expect(userOf(s)).toBeUndefined()
    expect(headersOf(s)).toEqual({ Authorization: '${auth.p-maker-fin-order.token}', 'X-Trace': 't1' })
  })

  it('不带身份:受管的几处都清(含 call.user、带空白的模板、小写键);手写的字面凭证保留', () => {
    const s = step({
      user: 'query-qa',
      headers: {
        authorization: '${ auth.p-maker-fin-order.token }',
        'X-Hand': 'Bearer handwritten',
        Authorization2: 'Bearer ${auth.qa1.token}',
      },
    })
    setStepExecutor(s, null)
    expect(userOf(s)).toBeUndefined()
    expect(headersOf(s)).toEqual({ 'X-Hand': 'Bearer handwritten', Authorization2: 'Bearer ${auth.qa1.token}' })
  })

  it('要注入时既有 Authorization 一并清(含手写的),保证只有一行 —— 与「服务」下拉同一口径', () => {
    const s = step({ user: 'query-qa', headers: { authorization: 'Bearer old', 'X-Trace': 't1' } })
    setStepExecutor(s, 'fin-service-uat')
    expect(headersOf(s)).toEqual({ Authorization: '${auth.fin-service-uat.token}', 'X-Trace': 't1' })
    expect(userOf(s)).toBeUndefined()
  })

  it('目标就是 call.user 里那个直接身份:call.user 留着,参与者的模板行清掉,不另写请求头', () => {
    const s = step({ user: 'query-qa', headers: { Authorization: '${auth.p-maker-fin-order.token}' } })
    setStepExecutor(s, 'query-qa')
    expect(userOf(s)).toBe('query-qa')
    expect(headersOf(s)).toEqual({})
  })

  it('别处的引用不动(请求体 / 策略 / 其他请求头各有各的用途)', () => {
    const s = step({ user: 'query-qa', headers: { 'X-Extra': '${auth.p-maker-fin-order.token}' } },
      { request: { body: { uid: '${auth.qa2.id}' } }, strategy: [{ target: '${auth.qa3.token}' }] })
    setStepExecutor(s, 'p-auditor-fin-order')
    setStepExecutor(s, null)
    expect(s.request).toEqual({ body: { uid: '${auth.qa2.id}' } })
    expect(s.strategy).toEqual([{ target: '${auth.qa3.token}' }])
    expect(headersOf(s)).toEqual({ 'X-Extra': '${auth.p-maker-fin-order.token}' })
  })

  it('没有 call / 没有请求头时安全;不带身份且本来就没有受管引用时不凭空造 headers', () => {
    const bare = { kind: 'step' } as unknown as StepView
    expect(() => setStepExecutor(bare, 'x')).not.toThrow()
    const s = step({})
    setStepExecutor(s, null)
    expect(headersOf(s)).toEqual({})
    const noHeaders = { kind: 'step', call: { service: 'fin.order' } } as unknown as StepView
    setStepExecutor(noHeaders, null)
    expect((noHeaders as unknown as { call: Record<string, unknown> }).call.headers).toBeUndefined()
    setStepExecutor(noHeaders, 'qa1')
    expect((noHeaders as unknown as { call: { headers: Record<string, unknown> } }).call.headers)
      .toEqual({ Authorization: '${auth.qa1.token}' })
  })
})

describe('directIdentityOf(选「直接身份」该用哪一个;第十八轮评审 P1-01)', () => {
  const registered = ['fin-dev', 'qa1']
  /** 注册表完整:登记了的可用,没登记的悬空 */
  const status = (n: string): DirectStatus => (registered.includes(n) ? 'usable' : 'dangling')
  const USE = (name: string) => ({ kind: 'use', name })
  const NONE = { kind: 'none' }

  it('受管的几处里已有直接身份:call.user 里的沿用;只有请求头里有 → 用请求头里的', () => {
    expect(directIdentityOf(
      step({ user: 'qa1', headers: { Authorization: '${auth.p-maker-fin-order.token}' } }),
      PARTS, 'fin.order', status)).toEqual(USE('qa1'))
    expect(directIdentityOf(
      step({ user: 'p-maker-fin-order', headers: { Authorization: '${auth.qa1.token}' } }),
      PARTS, 'fin.order', status)).toEqual(USE('qa1'))
  })

  it('call.user 引用的是参与者标签 → 不算直接身份(此前被沿用:选了直接身份、留了参与者)', () => {
    // 两处都是标签:受管的几处里没有直接身份 → 服务是已登记条目就用它
    expect(directIdentityOf(step({ user: 'p-maker-fin-order' }), PARTS, 'fin-dev', status))
      .toEqual(USE('fin-dev'))
    // 服务不是已登记条目 → none(没有可用的直接身份,调用面不改数据、明说去哪里选)
    expect(directIdentityOf(step({ user: 'p-maker-fin-order' }), PARTS, 'fin.order', status))
      .toEqual(NONE)
    expect(directIdentityOf(step({}), PARTS, 'fin.order', status)).toEqual(NONE)
    expect(directIdentityOf(step({}), PARTS, 'fin-dev', status)).toEqual(USE('fin-dev'))
  })

  it('两处都是直接身份且不同:沿用 call.user 里的(执行用户)', () => {
    expect(directIdentityOf(
      step({ user: 'qa1', headers: { Authorization: '${auth.qa9.token}' } }),
      PARTS, 'fin.order', status)).toEqual(USE('qa1'))
  })

  it('别处的身份引用、带字面量的手写凭证都不是候选;没有服务 / 空步骤安全', () => {
    expect(directIdentityOf(
      step({ headers: { 'X-Extra': '${auth.qa9.token}', Authorization: 'Bearer ${auth.qa8.token}' } }),
      PARTS, 'fin.order', status)).toEqual(NONE)
    expect(directIdentityOf(null, PARTS, 'fin-dev', status)).toEqual(USE('fin-dev'))
    expect(directIdentityOf(step({}), PARTS, '', status)).toEqual(NONE)
    // 别处引用的是已登记的条目也不算:它不归执行人管,不是「这一步已有的直接身份」
    const dangling = step({ user: 'missing-qa', headers: { 'X-Extra': '${auth.qa1.token}' } })
    expect(directIdentityOf(dangling, PARTS, 'fin.order', status)).toEqual(NONE)
    expect(danglingDirectOf(dangling, PARTS, status)).toBe('missing-qa')
  })

  it('受管的几处里的直接身份必须可用(已登记 / 待保存的草稿):悬空的引用不算,退到服务本身(第十九轮评审 P2-02)', () => {
    const s = step({ user: 'p-maker-fin-order', headers: { Authorization: '${auth.missing-qa.token}' } })
    // 此前:missing-qa 只因「不是参与者标签」被当成已有的直接身份沿用
    expect(directIdentityOf(s, PARTS, 'fin-dev', status)).toEqual(USE('fin-dev'))
    expect(directIdentityOf(s, PARTS, 'fin.order', status)).toEqual(NONE)
    expect(danglingDirectOf(s, PARTS, status)).toBe('missing-qa')
    // 可用的直接身份照旧优先于服务本身
    expect(directIdentityOf(step({ user: 'qa1' }), PARTS, 'fin-dev', status)).toEqual(USE('qa1'))
    expect(directIdentityOf(
      step({ user: 'missing-a', headers: { Authorization: '${auth.missing-b.token}' } }),
      PARTS, 'fin-dev', status)).toEqual(USE('fin-dev'))
  })

  it('悬空的与可用的各一处:用可用的那一处;没有悬空引用时 danglingDirectOf = null', () => {
    expect(directIdentityOf(
      step({ user: 'missing-a', headers: { Authorization: '${auth.qa1.token}' } }),
      PARTS, 'fin.order', status)).toEqual(USE('qa1'))
    expect(directIdentityOf(
      step({ user: 'qa1', headers: { Authorization: '${auth.missing-b.token}' } }),
      PARTS, 'fin.order', status)).toEqual(USE('qa1'))
    expect(danglingDirectOf(step({ user: 'qa1' }), PARTS, status)).toBeNull()
    expect(danglingDirectOf(null, PARTS, status)).toBeNull()
  })

  it('没法确认的不下结论(第二十轮评审 P2-02):受管位置上有一个没法确认的,就不越过它去用别的;服务本身没法确认也一样', () => {
    // 注册表被截断:zz-query 不在取到的那一页里(没法确认),fin-dev 在(可用)
    const truncated = (n: string): DirectStatus =>
      (n === 'zz-query' ? 'unknown' : status(n))
    const s = step({ user: 'zz-query', headers: { Authorization: '${auth.p-maker-fin-order.token}' } })
    // 此前:zz-query 被当成悬空引用,服务本身的 fin-dev 顶替了它
    expect(directIdentityOf(s, PARTS, 'fin-dev', truncated)).toEqual({ kind: 'unknown', names: ['zz-query'] })
    // 没法确认的不是悬空:提示不能对它下「不是已登记的条目」的结论
    expect(danglingDirectOf(s, PARTS, truncated)).toBeNull()
    // 按名确认有了 → 照常沿用
    expect(directIdentityOf(s, PARTS, 'fin-dev', (n) => (n === 'zz-query' ? 'usable' : status(n))))
      .toEqual(USE('zz-query'))
    // 按名确认没有(悬空)→ 才退到服务本身
    expect(directIdentityOf(s, PARTS, 'fin-dev', (n) => (n === 'fin-dev' ? 'usable' : 'dangling')))
      .toEqual(USE('fin-dev'))
    // 受管位置上确认没有、服务本身没法确认 → 同样不下结论
    expect(directIdentityOf(step({ user: 'missing-qa' }), PARTS, 'svc-x', (n) => (n === 'svc-x' ? 'unknown' : 'dangling')))
      .toEqual({ kind: 'unknown', names: ['svc-x'] })
    // 多个没法确认的都点名(call.user 在前)
    expect(directIdentityOf(
      step({ user: 'zz-a', headers: { Authorization: '${auth.zz-b.token}' } }),
      PARTS, '', () => 'unknown')).toEqual({ kind: 'unknown', names: ['zz-a', 'zz-b'] })
  })
})

describe('wrongServiceRefs(步骤里每一处引用的参与者标签是否属于本步骤的服务;第十九轮评审 P2-01)', () => {
  it('受管位置与手写位置都查;对得上的、不是参与者标签的不算', () => {
    const s = step({
      user: 'qa1',
      headers: {
        Authorization: '${auth.p-maker-fin-order.token}',     // 对得上
        'X-Extra': '${auth.p-maker-fin-audit.token}',         // fin.audit 上的标签 → 对不上
        'X-Ok': '${auth.qa9.token}',                           // 不是参与者标签
      },
    }, { request: { body: { who: '${auth.p-auditor-fin-order.token}' } } })   // 对得上
    expect(wrongServiceRefs(s, PARTS, 'fin.order')).toEqual([{
      site: { name: 'p-maker-fin-audit', where: 'header', header: 'X-Extra', whole: true },
      label: 'p-maker-fin-audit', service: 'fin.audit', here: 'p-maker-fin-order', key: 'maker',
    }])
    expect(wrongServiceRefs(s, PARTS, 'fin.pay')).toHaveLength(3)      // 三个标签都不是 fin.pay 上的
    expect(wrongServiceRefs(s, PARTS, '')).toHaveLength(3)
    expect(wrongServiceRefs(null, PARTS, 'fin.order')).toEqual([])
  })

  it('call.user 里的标签也查;带字面量的手写凭证里的标签同样算', () => {
    const s = step({ user: 'p-maker-fin-audit', headers: { Authorization: 'Bearer ${auth.p-maker-fin-audit.token}' } })
    const wrongs = wrongServiceRefs(s, PARTS, 'fin.order')
    expect(wrongs.map((w) => [w.site.where, w.site.header ?? null, w.site.whole, w.label])).toEqual([
      ['header', 'Authorization', false, 'p-maker-fin-audit'],
      ['call.user', null, true, 'p-maker-fin-audit'],
    ])
  })
})

describe('participantServiceMismatch(引用的标签是不是本步骤服务上的那一个;第十八轮评审 P2-01)', () => {
  const exOf = (s: StepView) => stepExecutorOf(s, PARTS)

  it('对得上 → null;对不上 → 标签所属的服务 + 它在本步骤服务上的标签', () => {
    expect(participantServiceMismatch(
      exOf(step({ headers: { Authorization: '${auth.p-maker-fin-order.token}' } })), PARTS, 'fin.order'))
      .toBeNull()
    // 制单人同时声明在 fin.order 与 fin.audit 上:fin.order 的步骤引用了 fin.audit 上的那一个
    expect(participantServiceMismatch(
      exOf(step({ headers: { Authorization: '${auth.p-maker-fin-audit.token}' } })), PARTS, 'fin.order'))
      .toEqual({ label: 'p-maker-fin-audit', service: 'fin.audit', here: 'p-maker-fin-order' })
  })

  it('参与者根本没在本步骤的服务上声明 → here = null', () => {
    expect(participantServiceMismatch(
      exOf(step({ headers: { Authorization: '${auth.p-maker-fin-audit.token}' } })), PARTS, 'fin.pay'))
      .toEqual({ label: 'p-maker-fin-audit', service: 'fin.audit', here: null })
  })

  it('不是参与者(未指定 / 直接身份 / 对不上)→ null;没有服务也算对不上', () => {
    expect(participantServiceMismatch(exOf(step({ user: 'qa1' })), PARTS, 'fin.order')).toBeNull()
    expect(participantServiceMismatch(exOf(step({})), PARTS, 'fin.order')).toBeNull()
    expect(participantServiceMismatch(
      exOf(step({ user: 'qa1', headers: { Authorization: '${auth.p-maker-fin-order.token}' } })),
      PARTS, 'fin.order')).toBeNull()
    expect(participantServiceMismatch(
      exOf(step({ headers: { Authorization: '${auth.p-maker-fin-order.token}' } })), PARTS, ''))
      .toEqual({ label: 'p-maker-fin-order', service: 'fin.order', here: null })
  })
})

describe('executorStampOf(受管几处的原值;第二十二轮评审 P2-02)', () => {
  it('只看 call.user 与各条 Authorization(不分大小写):这些变了快照就变;内容相同就是同一个快照', () => {
    const s = step({ user: 'qa1', headers: { Authorization: '${auth.p-maker-fin-order.token}', 'X-Trace': 't1' } })
    const before = executorStampOf(s)
    expect(executorStampOf(step({
      user: 'qa1', headers: { Authorization: '${auth.p-maker-fin-order.token}', 'X-Trace': 't1' },
    }))).toBe(before)
    headersOf(s)!.Authorization = 'Bearer ${auth.qa1.token}'       // 手改 Authorization 的值
    const afterEdit = executorStampOf(s)
    expect(afterEdit).not.toBe(before)
    delete headersOf(s)!.Authorization                             // 删掉一条
    const afterDelete = executorStampOf(s)
    expect(afterDelete).not.toBe(afterEdit)
    headersOf(s)!.authorization = 'Bearer x'                       // 新增一条小写的:键名不分大小写
    expect(executorStampOf(s)).not.toBe(afterDelete)
    const withUser = executorStampOf(s)
    ;(s as unknown as { call: { user?: unknown } }).call.user = 'qa2'   // call.user 变了
    expect(executorStampOf(s)).not.toBe(withUser)
    delete (s as unknown as { call: { user?: unknown } }).call.user
    expect(executorStampOf(s)).not.toBe(withUser)
  })

  it('不归执行人管的请求头改了不算;没有调用信息 / 空步骤安全', () => {
    const s = step({ user: 'qa1', headers: { 'X-Trace': 't1' } })
    const before = executorStampOf(s)
    headersOf(s)!['X-Trace'] = 't2'
    headersOf(s)!['X-Extra'] = 'Bearer ${auth.auditor1.token}'
    delete headersOf(s)!['X-Trace']
    expect(executorStampOf(s)).toBe(before)
    expect(executorStampOf(step({}))).toBe(executorStampOf(step({})))
    expect(executorStampOf(null)).toBe(executorStampOf(null))
    expect(executorStampOf(undefined)).toBe(executorStampOf(null))
  })
})
