/** 取数请求的生命周期(第十九轮评审 P1-01;台账 §3.130):序号、快照、作废、归属 */
import { describe, it, expect, vi } from 'vitest'
import { useValueSourceQuery } from '@/composables/useValueSourceQuery'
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

/** 一套最小的世界:当前步骤与下标、弹窗开没开、这一步的身份、身份明不明确 */
function mk() {
  const stepA = { kind: 'step', id: 'a' } as unknown as StepView
  const stepB = { kind: 'step', id: 'b' } as unknown as StepView
  const world = { step: stepA as StepView, idx: 0, open: true, alias: 'qa1' as string | null, clear: true, none: false }
  const prepare = vi.fn(async () => {})
  const fetcher = vi.fn(async (): Promise<Res> => resOf('fresh'))
  const q = useValueSourceQuery({
    current: () => (world.none ? null : { step: world.step, stepIndex: world.idx }),
    active: () => world.open,
    block: () => (world.clear ? null : { code: 'blocked', message: '身份不明确' }),
    prepare,
    context: () => ({ queryAlias: world.alias }),
    fetch: fetcher,
    present: (res) => ({ label: Object.keys(res.rows[0] ?? {})[0] ?? '', columns: ['x'] }),
  })
  return { q, world, stepA, stepB, prepare, fetcher }
}
const spec = { view: 'v', fields: [{ column: 'x' }] }

describe('useValueSourceQuery(取数请求的生命周期)', () => {
  it('正常一发:结果与归属写进状态,加载态收起', async () => {
    const { q, fetcher } = mk()
    await q.load(spec, false, null)
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(q.state.rows).toEqual([{ x: 'fresh' }])
    expect(q.state.loading).toBe(false)
    expect(q.state.error).toBeNull()
    expect(q.owns()).toBe(true)
  })

  it('旧请求晚于新请求返回:结果、失败、加载态都不再由它写(第十九轮评审 P1-01 情况一)', async () => {
    const { q, fetcher } = mk()
    const slow = deferred<Res>()
    const fast = deferred<Res>()
    fetcher.mockImplementationOnce(() => slow.promise).mockImplementationOnce(() => fast.promise)
    void q.load(spec, false, null)
    await tick()
    void q.load(spec, false, null)            // 重新查询:旧的那次作废
    await tick()
    expect(q.state.loading).toBe(true)
    slow.resolve(resOf('stale'))
    await tick()
    expect(q.state.rows).toEqual([])           // 旧结果不显示
    expect(q.state.loading).toBe(true)         // 旧请求的 finally 不收加载态
    fast.resolve(resOf('fresh'))
    await tick()
    expect(q.state.rows).toEqual([{ x: 'fresh' }])
    expect(q.state.loading).toBe(false)

    // 旧请求迟到的失败同样不算数
    const { q: q2, fetcher: f2 } = mk()
    const old = deferred<Res>()
    const cur = deferred<Res>()
    f2.mockImplementationOnce(() => old.promise).mockImplementationOnce(() => cur.promise)
    void q2.load(spec, false, null)
    await tick()
    void q2.load(spec, false, null)
    await tick()
    old.reject(new Error('迟到的失败'))
    await tick()
    expect(q2.state.error).toBeNull()
    expect(q2.state.loading).toBe(true)
  })

  it('等账户池期间换了步骤:不拿旧步骤的身份去配新步骤的下标,请求根本不发(情况二)', async () => {
    const { q, world, stepB, prepare, fetcher } = mk()
    const pool = deferred<void>()
    prepare.mockImplementationOnce(() => pool.promise)
    world.open = false                        // 评审的复现:先关弹窗,再换步骤
    void q.load(spec, false, null)
    await tick()
    expect(q.state.loading).toBe(true)
    world.step = stepB
    world.idx = 1
    pool.resolve()
    await tick()
    expect(fetcher).not.toHaveBeenCalled()
    expect(q.state.loading).toBe(false)
    expect(q.state.error).toBeNull()           // 弹窗没开着:不解释,悄悄作废
  })

  it('等账户池期间重新查询:旧的那一次醒来后不再发(只发新的一次)', async () => {
    const { q, prepare, fetcher } = mk()
    const poolA = deferred<void>()
    prepare.mockImplementationOnce(() => poolA.promise)
    void q.load(spec, false, null)
    await tick()
    void q.load(spec, false, null)            // 重新查询:旧的那次作废
    await tick()
    poolA.resolve()
    await tick()
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('请求在路上换了步骤(没人调 invalidate):回来也不写,并说明原因', async () => {
    const { q, world, stepB, fetcher } = mk()
    const pend = deferred<Res>()
    fetcher.mockImplementationOnce(() => pend.promise)
    void q.load(spec, false, null)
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

  it('查询上下文按快照传(步骤对象 + 发起时的下标),不是解析那一刻的「当前」', async () => {
    const { world, stepA, fetcher } = mk()
    const ctx = vi.fn(() => ({ queryAlias: world.alias }))
    const own = useValueSourceQuery({
      current: () => ({ step: world.step, stepIndex: world.idx }), active: () => world.open,
      block: () => null, prepare: async () => {}, context: ctx, fetch: async () => fetcher(),
      present: () => ({ label: '', columns: [] }),
    })
    world.idx = 3
    await own.load(spec, false, null)
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(ctx).toHaveBeenNthCalledWith(1, { step: stepA, stepIndex: 3, alias: null })
    // 归属记的是同一个下标与当时的身份;之后「当前」下标变了,选行前核对就不通过
    expect(own.owns()).toBe(true)
    expect(ctx).toHaveBeenLastCalledWith({ step: stepA, stepIndex: 3, alias: 'qa1' })
    world.idx = 4
    expect(own.owns()).toBe(false)
  })

  it('等账户池期间这一步的身份变得不明确:再过一遍闸,不发', async () => {
    const { q, world, prepare, fetcher } = mk()
    const pool = deferred<void>()
    prepare.mockImplementationOnce(() => pool.promise)
    void q.load(spec, false, null)
    await tick()
    world.clear = false
    pool.resolve()
    await tick()
    expect(fetcher).not.toHaveBeenCalled()
    expect(q.state.error).toMatchObject({ code: 'blocked' })
    expect(q.state.loading).toBe(false)
  })

  it('身份不明确:直接给提示,不等账户池、不发', async () => {
    const { q, world, prepare, fetcher } = mk()
    world.clear = false
    await q.load(spec, false, null)
    expect(prepare).not.toHaveBeenCalled()
    expect(fetcher).not.toHaveBeenCalled()
    expect(q.state.error).toMatchObject({ code: 'blocked', message: '身份不明确' })
  })

  it('在途请求被作废:弹窗开着 → 说明原因;弹窗已关 → 悄悄作废', async () => {
    const open = mk()
    const p1 = deferred<Res>()
    open.fetcher.mockImplementationOnce(() => p1.promise)
    void open.q.load(spec, false, null)
    await tick()
    open.q.invalidate()
    expect(open.q.state.loading).toBe(false)
    expect(open.q.state.error).toMatchObject({ code: 'query_context_changed' })
    expect(open.q.state.error?.message).toContain('重新取数')
    p1.resolve(resOf('late'))
    await tick()
    expect(open.q.state.rows).toEqual([])      // 作废之后回来的结果不写

    // 取到手的候选同样撤掉(换执行人这一下就撤,不等用户去点它);什么都没有时不解释
    const held = mk()
    held.q.invalidate()
    expect(held.q.state.error).toBeNull()
    await held.q.load(spec, false, null)
    expect(held.q.state.rows).toHaveLength(1)
    held.q.invalidate()
    expect(held.q.state.rows).toEqual([])
    expect(held.q.state.error).toMatchObject({ code: 'query_context_changed' })
    expect(held.q.owns()).toBe(false)

    const closed = mk()
    const p2 = deferred<Res>()
    closed.fetcher.mockImplementationOnce(() => p2.promise)
    void closed.q.load(spec, false, null)
    await tick()
    closed.world.open = false
    closed.q.invalidate()
    expect(closed.q.state.loading).toBe(false)
    expect(closed.q.state.error).toBeNull()
    p2.resolve(resOf('late'))
    await tick()
    expect(closed.q.state.rows).toEqual([])
  })

  it('新的一次取数被闸拦下、上一发还在途:加载态不留在「加载中」,上一发回来也不写', async () => {
    const { q, world, fetcher } = mk()
    const pend = deferred<Res>()
    fetcher.mockImplementationOnce(() => pend.promise)
    void q.load(spec, false, null)
    await tick()
    expect(q.state.loading).toBe(true)
    world.clear = false                         // 这一拍身份不明确了
    void q.load(spec, false, null)
    await tick()
    expect(q.state.error).toMatchObject({ code: 'blocked' })
    expect(q.state.loading).toBe(false)
    pend.resolve(resOf('late'))
    await tick()
    expect(q.state.rows).toEqual([])
    expect(q.state.error).toMatchObject({ code: 'blocked' })
  })

  it('结果取到之后换了步骤 / 换了执行人:归属对不上,选行前核对不通过', async () => {
    const a = mk()
    await a.q.load(spec, false, null)
    expect(a.q.owns()).toBe(true)
    a.world.alias = 'qa2'                       // 执行人换了
    expect(a.q.owns()).toBe(false)
    a.world.alias = 'qa1'
    a.world.idx = 1                             // 步骤换了(下标变了)
    expect(a.q.owns()).toBe(false)

    const b = mk()
    await b.q.load(spec, false, null)
    b.world.step = b.stepB
    expect(b.q.owns()).toBe(false)
    b.q.drop()
    expect(b.q.state.rows).toEqual([])
    expect(b.q.state.error).toMatchObject({ code: 'query_context_changed' })
    b.q.clearError()
    expect(b.q.state.error).toBeNull()
  })

  it('这次请求自己的失败照常显示;没有当前步骤时不发', async () => {
    const { q, fetcher, world } = mk()
    fetcher.mockImplementationOnce(async () => { throw new Error('上游挂了') })
    await q.load(spec, false, { q: 'x' })
    expect(q.state.error).toMatchObject({ code: '', message: '上游挂了' })
    expect(q.state.loading).toBe(false)
    expect(q.state.params).toEqual({ q: 'x' })
    fetcher.mockClear()
    world.none = true                          // 没有当前步骤
    await q.load(spec, true, null)
    expect(fetcher).not.toHaveBeenCalled()
  })
})
