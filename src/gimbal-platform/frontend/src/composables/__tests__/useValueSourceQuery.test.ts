/** 一次取数操作的全过程(第十九轮评审 P1-01;第二十轮评审 P1-01、P2-01、P2-03、P3-01):
 *  操作序号、快照、参数面、作废、归属 */
import { describe, it, expect, vi } from 'vitest'
import { sameRefs, useValueSourceQuery } from '@/composables/useValueSourceQuery'
import type { StepView } from '@/types/plate'

const tick = () => new Promise((r) => setTimeout(r, 0))

function deferred<T>() {
  let resolve!: (v: T) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
  return { promise, resolve, reject }
}

type Res = { view: string; rows: Array<Record<string, unknown>>; truncated: boolean
  fetched_at: string; cached: boolean; stale: boolean }
const resOf = (x: string): Res => ({
  view: 'v', rows: [{ x }], truncated: false, fetched_at: 'T', cached: false, stale: false,
})
type ParamFace = { params: string[]; prefill: Record<string, string> }
const NO_PARAMS: ParamFace = { params: [], prefill: {} }

const spec = { view: 'v', fields: [{ path: '$.a', column: 'x' }] }
const spec2 = { view: 'v2', fields: [{ path: '$.b', column: 'y' }] }

/** 一套最小的世界:当前步骤与下标、步骤的服务、取数身份的键、身份可不可取、视图索引
 *  给的参数面、锚点所在的数组行 */
function mk() {
  const stepA = { kind: 'step', id: 'a' } as unknown as StepView
  const stepB = { kind: 'step', id: 'b' } as unknown as StepView
  const world = {
    step: stepA as StepView, idx: 0, svc: 'svc-a', key: 'qa1', blocked: false, none: false,
    anchor: [] as unknown[],
  }
  const paramFace = vi.fn(async (): Promise<ParamFace> => NO_PARAMS)
  const prepare = vi.fn(async () => {})
  const fetcher = vi.fn(async (..._args: unknown[]): Promise<Res> => resOf('fresh'))
  const q = useValueSourceQuery({
    current: () => (world.none ? null : { step: world.step, stepIndex: world.idx }),
    identity: () => world.key,
    service: () => world.svc,
    anchor: () => world.anchor,
    block: () => (world.blocked ? { code: 'blocked', message: '身份不明确' } : null),
    paramFace,
    prepare,
    context: () => ({ queryAlias: world.key }),
    fetch: fetcher,
    present: (res) => ({ label: Object.keys(res.rows[0] ?? {})[0] ?? '', columns: ['x'] }),
  })
  return { q, world, stepA, stepB, paramFace, prepare, fetcher }
}

describe('useValueSourceQuery(一次取数操作的全过程)', () => {
  it('正常一发:开壳带着要查的视图与锚点,结果与归属写进状态,加载态收起', async () => {
    const { q, fetcher } = mk()
    await q.open(spec, '$.a')
    await tick()
    expect(q.state.open).toBe(true)
    expect(q.state.group).toEqual(spec)
    expect(q.state.anchorPath).toBe('$.a')
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(fetcher.mock.calls[0][1]).toBe('v')
    expect(q.state.rows).toEqual([{ x: 'fresh' }])
    expect(q.state.loading).toBe(false)
    expect(q.state.error).toBeNull()
    expect(q.owns()).toBe(true)
  })

  it('sameRefs(锚点所在的数组行按位置比):对象比引用、原始值比值;长度不同就是不同', () => {
    const row = { id: 1 }
    expect(sameRefs([], [])).toBe(true)
    expect(sameRefs([2, row, 'a'], [2, row, 'a'])).toBe(true)
    expect(sameRefs([2, row], [2, { id: 1 }])).toBe(false)      // 内容一样,不是同一行
    expect(sameRefs([2, row], [2, row, 'a'])).toBe(false)
    expect(sameRefs([2, 'a'], [2, 'b'])).toBe(false)
  })

  it('等视图索引期间又点了一次取数按钮:后点的开它的;先点的索引回来不再开、不再查;关掉弹窗之后它回来也不把弹窗重新打开(第二十轮评审 P1-01)', async () => {
    const { q, paramFace, fetcher } = mk()
    const slow = deferred<ParamFace>()
    paramFace.mockImplementationOnce(() => slow.promise)
    void q.open(spec, '$.a')                        // 先点:视图索引慢
    await tick()
    expect(q.state.open).toBe(false)                // 索引没回来不开壳
    paramFace.mockResolvedValueOnce(NO_PARAMS)
    void q.open(spec2, '$.b')                       // 又点:索引快
    await tick()
    expect(q.state.open).toBe(true)
    expect(q.state.group).toEqual(spec2)
    expect(q.state.anchorPath).toBe('$.b')
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(fetcher.mock.calls[0][1]).toBe('v2')
    slow.resolve(NO_PARAMS)                         // 先点的索引这时才回
    await tick()
    expect(q.state.group).toEqual(spec2)
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(q.owns()).toBe(true)

    // 关掉弹窗之后先点的索引才回
    const again = deferred<ParamFace>()
    paramFace.mockImplementationOnce(() => again.promise)
    void q.open(spec, '$.a')
    await tick()
    q.close()
    again.resolve(NO_PARAMS)
    await tick()
    expect(q.state.open).toBe(false)
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('连点两次取数按钮,先点的那次索引回来时不动后来那次:a 先回 → b 照常取数;b 先回 → b 还能刷新(第二十一轮评审 P2-01)', async () => {
    // a 的索引先回(过期),b 的索引后回
    const x = mk()
    const ia = deferred<ParamFace>()
    const ib = deferred<ParamFace>()
    x.paramFace.mockImplementationOnce(() => ia.promise).mockImplementationOnce(() => ib.promise)
    void x.q.open(spec, '$.a')
    await tick()
    void x.q.open(spec2, '$.b')
    await tick()
    ia.resolve(NO_PARAMS)
    await tick()
    expect(x.fetcher).not.toHaveBeenCalled()
    ib.resolve(NO_PARAMS)
    await tick()
    expect(x.q.state.group).toEqual(spec2)
    // 此前:过期的那次把当前操作清掉了,b 的查询发不出去
    expect(x.fetcher).toHaveBeenCalledTimes(1)
    expect(x.fetcher.mock.calls[0][1]).toBe('v2')

    // b 的索引先回(开壳、取数),a 的索引后回(过期)
    const y = mk()
    const ja = deferred<ParamFace>()
    const jb = deferred<ParamFace>()
    y.paramFace.mockImplementationOnce(() => ja.promise).mockImplementationOnce(() => jb.promise)
    void y.q.open(spec, '$.a')
    await tick()
    void y.q.open(spec2, '$.b')
    await tick()
    jb.resolve(NO_PARAMS)
    await tick()
    expect(y.q.state.group).toEqual(spec2)
    ja.resolve(NO_PARAMS)
    await tick()
    expect(y.q.state.group).toEqual(spec2)
    expect(y.q.state.error).toBeNull()
    await y.q.refresh()
    // 此前:刷新被拦下,提示「重新取数」
    expect(y.fetcher).toHaveBeenCalledTimes(2)
    expect(y.q.owns()).toBe(true)
  })

  it('等账户池期间关弹窗:账户池回来之后不再发请求(第二十一轮评审 P2-02 情况一)', async () => {
    const { q, prepare, fetcher } = mk()
    const pool = deferred<void>()
    prepare.mockImplementationOnce(() => pool.promise)
    void q.open(spec, '$.a')
    await tick()
    expect(q.state.loading).toBe(true)
    q.close()
    pool.resolve()
    await tick()
    // 此前:作废只占操作序号,行集请求回来核的是请求序号 —— 弹窗关了还把查询发了出去
    expect(fetcher).not.toHaveBeenCalled()
    expect(q.state.loading).toBe(false)
  })

  it('作废之后旧请求的失败不盖掉刚留下的说明(第二十一轮评审 P2-02 情况二)', async () => {
    const { q, world, fetcher } = mk()
    const pend = deferred<Res>()
    fetcher.mockImplementationOnce(() => pend.promise)
    void q.open(spec, '$.a')
    await tick()
    world.key = 'qa2'
    q.invalidate()
    expect(q.state.error?.message).toContain('重新取数')
    pend.reject(new Error('old-error'))
    await tick()
    // 此前:被 old-error 盖掉
    expect(q.state.error?.message).toContain('重新取数')
    expect(q.state.error?.message).not.toContain('old-error')
  })

  it('锚点所在的数组行进了快照:点下去之后那一行变了(行被删除、前面插入、重排)—— 索引回来不开壳、候选不写回、刷新被拦下(第二十一轮评审 P1-01)', async () => {
    // 等视图索引期间那一行没了(A 被删,B 顶上来)
    const a = mk()
    const idx = deferred<ParamFace>()
    a.paramFace.mockImplementationOnce(() => idx.promise)
    a.world.anchor = ['fees', 2, { cost_id: 'A-0' }]
    void a.q.open(spec, '$.fees[0].cost_id')
    await tick()
    expect(a.q.state.anchorPath).toBe('$.fees[0].cost_id')
    a.world.anchor = ['fees', 1, { cost_id: 'B-0' }]
    idx.resolve(NO_PARAMS)
    await tick()
    expect(a.q.state.open).toBe(false)                  // 此前:照常开壳,为 A 查的候选写进 B
    expect(a.fetcher).not.toHaveBeenCalled()

    // 候选已在手里时那一行变了:选行前核对不通过
    const b = mk()
    const rowA = { cost_id: 'A-0' }
    b.world.anchor = ['fees', 2, rowA]
    void b.q.open(spec, '$.fees[0].cost_id')
    await tick()
    expect(b.q.owns()).toBe(true)
    rowA.cost_id = 'A-1'                                // 还是那一行(改了行里的字段):照旧
    expect(b.q.owns()).toBe(true)
    b.world.anchor = ['fees', 1, { cost_id: 'B-0' }]
    expect(b.q.owns()).toBe(false)                      // 此前:步骤、身份都没变,核对通过
    await b.q.refresh()
    expect(b.fetcher).toHaveBeenCalledTimes(1)           // 刷新也被拦下
    expect(b.q.state.error?.message).toContain('重新取数')

    // 在途的行集请求在路上那一行变了(没人调 invalidate):回来不写
    const c = mk()
    const pend = deferred<Res>()
    c.fetcher.mockImplementationOnce(() => pend.promise)
    c.world.anchor = ['fees', 2, rowA]
    void c.q.open(spec, '$.fees[0].cost_id')
    await tick()
    c.world.anchor = ['fees', 2, { cost_id: 'B-0' }]    // 重排:长度没变,那一行换了
    pend.resolve(resOf('late'))
    await tick()
    expect(c.q.state.rows).toEqual([])
    expect(c.q.state.error?.message).toContain('重新取数')

    // 嵌套数组:外层那一行变了也算(每一层都比)
    const d = mk()
    d.world.anchor = ['orders', 1, { id: 'o1' }, 'fees', 1, { cost_id: 'A-0' }]
    void d.q.open(spec, '$.orders[0].fees[0].cost_id')
    await tick()
    expect(d.q.owns()).toBe(true)
    d.world.anchor = ['orders', 1, { id: 'o2' }, 'fees', 1, { cost_id: 'A-0' }]
    expect(d.q.owns()).toBe(false)
  })

  it('步骤的服务进了快照:没有执行人、请求头里也没有身份引用时,两个服务算出的身份名字一样(都是空串)—— 换了服务也是另一次取数(第二十二轮评审 P2-01)', async () => {
    // 等视图索引期间换了服务(没人调 invalidate):索引回来不开壳、不发
    const a = mk()
    const idx = deferred<ParamFace>()
    a.paramFace.mockImplementationOnce(() => idx.promise)
    a.world.key = ''
    void a.q.open(spec, '$.a')
    await tick()
    a.world.svc = 'svc-b'                              // 身份的键没变(还是空串)
    idx.resolve(NO_PARAMS)
    await tick()
    expect(a.q.state.open).toBe(false)                 // 此前:照常开壳,按新服务的身份去查
    expect(a.fetcher).not.toHaveBeenCalled()

    // 等账户池期间换了服务:醒来不发
    const b = mk()
    const pool = deferred<void>()
    b.prepare.mockImplementationOnce(() => pool.promise)
    void b.q.open(spec, '$.a')
    await tick()
    b.world.svc = 'svc-b'
    pool.resolve()
    await tick()
    expect(b.fetcher).not.toHaveBeenCalled()

    // 候选已在手里时换了服务:选行前核对不通过,刷新被拦下
    const c = mk()
    void c.q.open(spec, '$.a')
    await tick()
    expect(c.q.owns()).toBe(true)
    c.world.svc = 'svc-b'
    expect(c.q.owns()).toBe(false)                     // 此前:步骤、身份都没变,核对通过
    await c.q.refresh()
    expect(c.fetcher).toHaveBeenCalledTimes(1)          // 只有刚才那一次
    expect(c.q.state.error?.message).toContain('重新取数')
    expect(c.q.state.error?.message).toContain('服务')

    // 行集在路上时换了服务:回来不写
    const d = mk()
    const pend = deferred<Res>()
    d.fetcher.mockImplementationOnce(() => pend.promise)
    void d.q.open(spec, '$.a')
    await tick()
    d.world.svc = 'svc-b'
    pend.resolve(resOf('late'))
    await tick()
    expect(d.q.state.rows).toEqual([])
    expect(d.q.state.error?.message).toContain('重新取数')
  })

  it('等视图索引期间换了步骤 / 取数身份变了 / 作废了:不按旧操作开壳、不发', async () => {
    const a = mk()
    const p1 = deferred<ParamFace>()
    a.paramFace.mockImplementationOnce(() => p1.promise)
    void a.q.open(spec, '$.a')
    await tick()
    a.world.step = a.stepB
    a.world.idx = 1
    p1.resolve(NO_PARAMS)
    await tick()
    expect(a.q.state.open).toBe(false)
    expect(a.fetcher).not.toHaveBeenCalled()

    const b = mk()
    const p2 = deferred<ParamFace>()
    b.paramFace.mockImplementationOnce(() => p2.promise)
    void b.q.open(spec, '$.a')
    await tick()
    b.world.key = 'qa2'
    p2.resolve(NO_PARAMS)
    await tick()
    expect(b.q.state.open).toBe(false)
    expect(b.fetcher).not.toHaveBeenCalled()

    const c = mk()
    const p3 = deferred<ParamFace>()
    c.paramFace.mockImplementationOnce(() => p3.promise)
    void c.q.open(spec, '$.a')
    await tick()
    c.q.invalidate()
    p3.resolve(NO_PARAMS)
    await tick()
    expect(c.q.state.open).toBe(false)
    expect(c.fetcher).not.toHaveBeenCalled()
  })

  it('又点了一次取数按钮:上一发在途的行集请求作废 —— 它回来既不写状态,也不把新的一次带塌', async () => {
    const { q, paramFace, fetcher } = mk()
    const a = deferred<Res>()
    fetcher.mockImplementationOnce(() => a.promise)
    void q.open(spec, '$.a')                        // a:行集请求在途
    await tick()
    expect(q.state.loading).toBe(true)
    const idx = deferred<ParamFace>()
    paramFace.mockImplementationOnce(() => idx.promise)
    void q.open(spec2, '$.b')                       // 又点了一次:这次的视图索引慢
    await tick()
    a.resolve(resOf('late-a'))                      // 上一发这时才回
    await tick()
    expect(q.state.open).toBe(false)                // 新的一次还没开壳
    expect(q.state.error).toBeNull()                // 上一发回来不被当成「换了步骤」去说明
    idx.resolve(NO_PARAMS)
    await tick()
    expect(q.state.open).toBe(true)                 // 新的那一次照常开壳、取数
    expect(q.state.group).toEqual(spec2)
    expect(q.state.rows).toEqual([{ x: 'fresh' }])
    expect(q.owns()).toBe(true)
  })

  it('参数面视图:开壳停在参数段、不发;确认参数(空值剔除)才拉行集,刷新复用携参', async () => {
    const { q, paramFace, fetcher } = mk()
    paramFace.mockResolvedValueOnce({
      params: ['customer_id', 'note'], prefill: { customer_id: 'C9', note: '' },
    })
    void q.open(spec, '$.a')
    await tick()
    expect(q.state.open).toBe(true)
    expect(q.state.paramFields).toEqual(['customer_id', 'note'])
    expect(q.state.paramPrefill).toEqual({ customer_id: 'C9', note: '' })
    expect(fetcher).not.toHaveBeenCalled()
    await q.query({ customer_id: ' C1 ', note: '  ' })
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(fetcher.mock.calls[0][3]).toEqual({ customer_id: 'C1' })
    expect(q.state.params).toEqual({ customer_id: 'C1' })
    await q.refresh()
    expect(fetcher.mock.calls[1][2]).toBe(true)
    expect(fetcher.mock.calls[1][3]).toEqual({ customer_id: 'C1' })
  })

  it('参数填写阶段作废(换了步骤 / 身份):参数面撤掉并说明;之后确认参数不发、选行不写回(第二十轮评审 P2-01)', async () => {
    const { q, world, paramFace, fetcher } = mk()
    paramFace.mockResolvedValueOnce({ params: ['customer_id'], prefill: {} })
    void q.open(spec, '$.a')
    await tick()
    expect(q.state.paramFields).toEqual(['customer_id'])
    world.key = 'qa2'
    q.invalidate()
    expect(q.state.open).toBe(true)                 // 弹窗还开着,但只剩说明
    expect(q.state.paramFields).toEqual([])
    expect(q.state.paramPrefill).toEqual({})
    expect(q.state.error).toMatchObject({ code: 'query_context_changed' })
    expect(q.state.error?.message).toContain('重新取数')
    await q.query({ customer_id: 'C1' })
    expect(fetcher).not.toHaveBeenCalled()
    expect(q.state.error).toMatchObject({ code: 'query_context_changed' })
    expect(q.owns()).toBe(false)
  })

  it('操作还在、但已经不属于这一步 / 这个身份(调用面还没来得及作废):确认参数不等账户池、不发,撤掉参数面并说明', async () => {
    const { q, world, paramFace, prepare, fetcher } = mk()
    paramFace.mockResolvedValueOnce({ params: ['customer_id'], prefill: {} })
    void q.open(spec, '$.a')
    await tick()
    await q.query({ customer_id: 'C1' })               // 第一次:正常取到
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(prepare).toHaveBeenCalledTimes(1)
    world.key = 'qa2'                                  // 身份变了,还没调 invalidate
    await q.query({ customer_id: 'C2' })
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(prepare).toHaveBeenCalledTimes(1)            // 不等账户池
    expect(q.state.loading).toBe(false)
    expect(q.state.paramFields).toEqual([])
    expect(q.state.error).toMatchObject({ code: 'query_context_changed' })
  })

  it('旧请求晚于新请求返回:结果、失败、加载态都不再由它写(第十九轮评审 P1-01 情况一)', async () => {
    const { q, fetcher } = mk()
    const slow = deferred<Res>()
    const fast = deferred<Res>()
    fetcher.mockImplementationOnce(() => slow.promise)
    void q.open(spec, '$.a')                        // 第一发:慢
    await tick()
    fetcher.mockImplementationOnce(() => fast.promise)
    void q.refresh()                                // 重新查询:旧的那次作废
    await tick()
    expect(q.state.loading).toBe(true)
    slow.resolve(resOf('stale'))
    await tick()
    expect(q.state.rows).toEqual([])                // 旧结果不显示
    expect(q.state.loading).toBe(true)              // 旧请求的 finally 不收加载态
    fast.resolve(resOf('fresh'))
    await tick()
    expect(q.state.rows).toEqual([{ x: 'fresh' }])
    expect(q.state.loading).toBe(false)

    // 旧请求迟到的失败同样不算数
    const { q: q2, fetcher: f2 } = mk()
    const old = deferred<Res>()
    const cur = deferred<Res>()
    f2.mockImplementationOnce(() => old.promise)
    void q2.open(spec, '$.a')
    await tick()
    f2.mockImplementationOnce(() => cur.promise)
    void q2.refresh()
    await tick()
    old.reject(new Error('迟到的失败'))
    await tick()
    expect(q2.state.error).toBeNull()
    expect(q2.state.loading).toBe(true)
  })

  it('等账户池期间换了步骤:不拿旧步骤的身份去配新步骤的下标,请求根本不发(第十九轮评审 P1-01 情况二);换了身份同样不发', async () => {
    const a = mk()
    const pool = deferred<void>()
    a.prepare.mockImplementationOnce(() => pool.promise)
    void a.q.open(spec, '$.a')
    await tick()
    expect(a.q.state.loading).toBe(true)
    a.world.step = a.stepB
    a.world.idx = 1
    pool.resolve()
    await tick()
    expect(a.fetcher).not.toHaveBeenCalled()
    expect(a.q.state.loading).toBe(false)
    expect(a.q.state.error).toMatchObject({ code: 'query_context_changed' })   // 弹窗开着:说明

    const b = mk()
    const pool2 = deferred<void>()
    b.prepare.mockImplementationOnce(() => pool2.promise)
    void b.q.open(spec, '$.a')
    await tick()
    b.world.key = 'qa2'
    pool2.resolve()
    await tick()
    expect(b.fetcher).not.toHaveBeenCalled()
    expect(b.q.state.error).toMatchObject({ code: 'query_context_changed' })
  })

  it('等账户池期间重新查询:旧的那一次醒来后不再发(只发新的一次)', async () => {
    const { q, prepare, fetcher } = mk()
    const poolA = deferred<void>()
    prepare.mockImplementationOnce(() => poolA.promise)
    void q.open(spec, '$.a')
    await tick()
    void q.refresh()
    await tick()
    poolA.resolve()
    await tick()
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('请求在路上换了步骤(没人调 invalidate):回来也不写,并说明原因', async () => {
    const { q, world, stepB, fetcher } = mk()
    const pend = deferred<Res>()
    fetcher.mockImplementationOnce(() => pend.promise)
    void q.open(spec, '$.a')
    await tick()
    expect(fetcher).toHaveBeenCalledTimes(1)
    world.step = stepB
    world.idx = 1
    pend.resolve(resOf('late'))
    await tick()
    expect(q.state.rows).toEqual([])
    expect(q.state.loading).toBe(false)
    expect(q.state.error).toMatchObject({ code: 'query_context_changed' })
    expect(q.owns()).toBe(false)
  })

  it('查询上下文按快照传(点按钮那一刻的步骤与下标),归属也按它记', async () => {
    const { world, stepA, fetcher } = mk()
    const ctx = vi.fn(() => ({ queryAlias: world.key }))
    const own = useValueSourceQuery({
      current: () => ({ step: world.step, stepIndex: world.idx }),
      service: () => 'svc-a',
      identity: () => world.key,
      anchor: () => [],
      block: () => null,
      paramFace: async () => NO_PARAMS,
      prepare: async () => {},
      context: ctx,
      fetch: async () => fetcher(),
      present: () => ({ label: '', columns: [] }),
    })
    world.idx = 3
    void own.open(spec, '$.a')
    await tick()
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(ctx).toHaveBeenNthCalledWith(1, expect.objectContaining({ step: stepA, stepIndex: 3 }))
    // 归属记的是同一个下标;之后「当前」下标变了,选行前核对就不通过
    expect(own.owns()).toBe(true)
    world.idx = 4
    expect(own.owns()).toBe(false)
  })

  it('等账户池之后这一步的身份变得不可取:再过一遍闸,不发', async () => {
    const { q, world, prepare, fetcher } = mk()
    const pool = deferred<void>()
    prepare.mockImplementationOnce(() => pool.promise)
    void q.open(spec, '$.a')
    await tick()
    world.blocked = true
    pool.resolve()
    await tick()
    expect(fetcher).not.toHaveBeenCalled()
    expect(q.state.error).toMatchObject({ code: 'blocked' })
    expect(q.state.loading).toBe(false)
  })

  it('身份不可取:弹窗照开,里面是那句提示 —— 不等账户池、不发', async () => {
    const { q, world, prepare, fetcher } = mk()
    world.blocked = true
    void q.open(spec, '$.a')
    await tick()
    expect(q.state.open).toBe(true)
    expect(prepare).not.toHaveBeenCalled()
    expect(fetcher).not.toHaveBeenCalled()
    expect(q.state.error).toMatchObject({ code: 'blocked', message: '身份不明确' })
  })

  it('作废:弹窗开着 → 在途的、取到手的候选都撤掉并说明;已关 → 悄悄作废;什么都没有 → 不解释', async () => {
    const held = mk()
    void held.q.open(spec, '$.a')
    await tick()
    expect(held.q.state.rows).toHaveLength(1)
    held.q.invalidate()
    expect(held.q.state.rows).toEqual([])
    expect(held.q.state.error).toMatchObject({ code: 'query_context_changed' })
    expect(held.q.owns()).toBe(false)

    const flight = mk()
    const p1 = deferred<Res>()
    flight.fetcher.mockImplementationOnce(() => p1.promise)
    void flight.q.open(spec, '$.a')
    await tick()
    flight.q.invalidate()
    expect(flight.q.state.loading).toBe(false)
    expect(flight.q.state.error?.message).toContain('重新取数')
    p1.resolve(resOf('late'))
    await tick()
    expect(flight.q.state.rows).toEqual([])         // 作废之后回来的结果不写

    const empty = mk()
    empty.q.state.open = true
    empty.q.invalidate()
    expect(empty.q.state.error).toBeNull()

    const closed = mk()
    const p2 = deferred<Res>()
    closed.fetcher.mockImplementationOnce(() => p2.promise)
    void closed.q.open(spec, '$.a')
    await tick()
    closed.q.close()
    expect(closed.q.state.open).toBe(false)
    expect(closed.q.state.loading).toBe(false)
    expect(closed.q.state.error).toBeNull()
    p2.resolve(resOf('late'))
    await tick()
    expect(closed.q.state.rows).toEqual([])
  })

  it('新的一次被闸拦下、上一发还在途:加载态不留在「加载中」,上一发回来也不写', async () => {
    const { q, world, fetcher } = mk()
    const pend = deferred<Res>()
    fetcher.mockImplementationOnce(() => pend.promise)
    void q.open(spec, '$.a')
    await tick()
    expect(q.state.loading).toBe(true)
    world.blocked = true                            // 这一拍身份不可取了
    await q.refresh()
    expect(q.state.error).toMatchObject({ code: 'blocked' })
    expect(q.state.loading).toBe(false)
    pend.resolve(resOf('late'))
    await tick()
    expect(q.state.rows).toEqual([])
    expect(q.state.error).toMatchObject({ code: 'blocked' })
  })

  it('归属:取到之后换了身份 / 换了步骤 → 选行前核对不通过;身份的键没变但现在不可取了(执行人变得不明确 / 跨服务标签)同样不通过(第二十轮评审 P2-03);drop / clearError', async () => {
    const a = mk()
    void a.q.open(spec, '$.a')
    await tick()
    expect(a.q.owns()).toBe(true)
    a.world.key = 'qa2'                             // 身份变了
    expect(a.q.owns()).toBe(false)
    a.world.key = 'qa1'
    a.world.idx = 1                                 // 步骤换了(下标变了)
    expect(a.q.owns()).toBe(false)

    const b = mk()
    b.paramFace.mockResolvedValueOnce({ params: ['customer_id'], prefill: {} })
    void b.q.open(spec, '$.a')
    await tick()
    await b.q.query({ customer_id: 'C1' })             // 参数面视图:取到候选
    expect(b.q.owns()).toBe(true)
    expect(b.q.state.paramFields).toEqual(['customer_id'])
    b.world.blocked = true
    expect(b.q.owns()).toBe(false)                  // 此前:只比名字,照旧写回
    b.q.drop()
    expect(b.q.state.rows).toEqual([])
    expect(b.q.state.paramFields).toEqual([])       // 参数面也撤:不能再回去改参数提交
    expect(b.q.state.error).toMatchObject({ code: 'query_context_changed' })
    b.q.clearError()
    expect(b.q.state.error).toBeNull()

    // 身份的键没变,解析出来的查询别名变了(域内首键的回退随本人账户池变):同样不写回
    const { stepA } = mk()
    const world = { step: stepA, idx: 0, alias: 'qa1' as string | null }
    const own = useValueSourceQuery({
      current: () => ({ step: world.step, stepIndex: world.idx }),
      service: () => 'svc-a',
      identity: () => 'qa1',
      anchor: () => [],
      block: () => null,
      paramFace: async () => NO_PARAMS,
      prepare: async () => {},
      context: () => ({ queryAlias: world.alias }),
      fetch: async () => resOf('fresh'),
      present: () => ({ label: '', columns: [] }),
    })
    void own.open(spec, '$.a')
    await tick()
    expect(own.owns()).toBe(true)
    world.alias = 'qa9'
    expect(own.owns()).toBe(false)
  })

  it('这次请求自己的失败照常显示;重新查询时上一次的失败不再挂着;没有当前步骤不开壳', async () => {
    const { q, fetcher, world } = mk()
    fetcher.mockImplementationOnce(async () => { throw new Error('上游挂了') })
    void q.open(spec, '$.a')
    await tick()
    expect(q.state.error).toMatchObject({ code: '', message: '上游挂了' })
    expect(q.state.loading).toBe(false)
    const pend = deferred<Res>()
    fetcher.mockImplementationOnce(() => pend.promise)
    void q.refresh()                                // 重新查询:加载期间不挂着上一次的失败
    await tick()
    expect(q.state.loading).toBe(true)
    expect(q.state.error).toBeNull()
    pend.resolve(resOf('ok'))
    await tick()
    expect(q.state.rows).toEqual([{ x: 'ok' }])
    fetcher.mockClear()
    world.none = true                               // 没有当前步骤
    await q.open(spec, '$.a')
    expect(q.state.open).toBe(false)
    expect(fetcher).not.toHaveBeenCalled()
  })

  it('结果的元数据与行集一起清:新查询在路上、作废、丢弃候选之后,上一视图的截断 / 缓存副本 / 取数时间不残留(第二十轮评审 P3-01)', async () => {
    const { q, fetcher } = mk()
    const meta = { truncated: true, stale: true, fetched_at: 'T1' }
    fetcher.mockResolvedValueOnce({ ...resOf('a1'), ...meta })
    void q.open(spec, '$.a')
    await tick()
    expect(q.state).toMatchObject({ truncated: true, stale: true, fetchedAt: 'T1' })
    const pend = deferred<Res>()
    fetcher.mockImplementationOnce(() => pend.promise)
    void q.refresh()                                // 新查询还在路上
    await tick()
    expect(q.state.loading).toBe(true)
    expect(q.state).toMatchObject({ truncated: false, stale: false, fetchedAt: '', rows: [] })
    pend.resolve({ ...resOf('a2'), ...meta, fetched_at: 'T2' })
    await tick()
    expect(q.state).toMatchObject({ truncated: true, stale: true, fetchedAt: 'T2' })
    q.invalidate()
    expect(q.state).toMatchObject({ truncated: false, stale: false, fetchedAt: '', rows: [] })
    // 又开一次:第一发在路上时同样没有残留
    const pend2 = deferred<Res>()
    fetcher.mockImplementationOnce(() => pend2.promise)
    void q.open(spec, '$.a')
    await tick()
    expect(q.state).toMatchObject({ loading: true, truncated: false, stale: false, fetchedAt: '' })
    pend2.resolve({ ...resOf('a3'), ...meta })
    await tick()
    q.drop()
    expect(q.state).toMatchObject({ truncated: false, stale: false, fetchedAt: '', rows: [] })
  })
})
