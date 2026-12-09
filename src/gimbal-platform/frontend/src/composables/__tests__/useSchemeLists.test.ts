// useSchemeLists.test.ts — 「按方案导出」的方案清单预取:四种状态分得清,
// 失败不缓存成空、晚到的响应不串场景、只认最近一次请求。
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { useSchemeLists } from '@/composables/useSchemeLists'
import * as composerApi from '@/api/scenario-composer'
import type { SchemeV2 } from '@/api/scenario-composer'

vi.mock('@/api/scenario-composer', () => ({ listRunSchemes: vi.fn() }))

const scheme = (schemeId: string, name: string): SchemeV2 => ({
  schemeId, name, isDefault: true, dataSetSelection: [], injectionEntryIds: [],
  serviceBindings: {}, options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
} as unknown as SchemeV2)

/** 可控的取数桩:按调用顺序挂起 / 放行 */
function deferred() {
  const calls: { id: string; resolve: (v: SchemeV2[]) => void; reject: (e: unknown) => void }[] = []
  vi.mocked(composerApi.listRunSchemes).mockImplementation(((id: string) =>
    new Promise<SchemeV2[]>((resolve, reject) => { calls.push({ id, resolve, reject }) })) as never)
  return calls
}

describe('useSchemeLists', () => {
  beforeEach(() => { vi.mocked(composerApi.listRunSchemes).mockReset() })

  it('没取过 → null;加载中 / 已就绪 / 没有方案 / 加载失败 各是一种状态', async () => {
    const lists = useSchemeLists()
    expect(lists.stateOf('sc-a')).toBeNull()

    vi.mocked(composerApi.listRunSchemes).mockResolvedValueOnce([scheme('s1', '回归')])
    const p = lists.load('sc-a')
    expect(lists.stateOf('sc-a')).toEqual({ status: 'loading', items: [] })
    await p
    expect(lists.stateOf('sc-a')).toEqual({ status: 'ready', items: [scheme('s1', '回归')] })

    vi.mocked(composerApi.listRunSchemes).mockResolvedValueOnce([])
    await lists.load('sc-b')
    expect(lists.stateOf('sc-b')).toEqual({ status: 'ready', items: [] })   // 真的没有

    vi.mocked(composerApi.listRunSchemes).mockRejectedValueOnce(new Error('500'))
    await lists.load('sc-c')
    expect(lists.stateOf('sc-c')).toEqual({ status: 'error', items: [] })   // 失败 ≠ 没有
  })

  it('已就绪不重复取;加载中不重复发;失败后每次打开都重试', async () => {
    vi.mocked(composerApi.listRunSchemes).mockResolvedValue([scheme('s1', '回归')])
    const lists = useSchemeLists()

    await lists.load('sc-a')
    await lists.load('sc-a')                      // 已就绪:不再取
    expect(composerApi.listRunSchemes).toHaveBeenCalledTimes(1)

    const loading = lists.load('sc-b')
    void lists.load('sc-b')                       // 加载中:不再发一次
    expect(composerApi.listRunSchemes).toHaveBeenCalledTimes(2)
    await loading

    vi.mocked(composerApi.listRunSchemes).mockRejectedValue(new Error('500'))
    await lists.load('sc-c')
    await lists.load('sc-c')                      // 失败:打开即重试
    await lists.load('sc-c', { force: true })
    expect(vi.mocked(composerApi.listRunSchemes).mock.calls.filter(
      ([id]) => id === 'sc-c').length).toBe(3)
    expect(lists.stateOf('sc-c')?.status).toBe('error')
  })

  it('A 的晚到响应只写 A 那一格,碰不到 B;同一场景只认最近一次请求', async () => {
    const calls = deferred()
    const lists = useSchemeLists()

    void lists.load('sc-a')                       // A:挂起
    void lists.load('sc-b')                       // B:挂起
    calls[1]!.resolve([scheme('s-b', 'B 的方案')])
    await Promise.resolve()
    calls[0]!.resolve([scheme('s-a', 'A 的方案')])   // A 的慢响应后到
    await Promise.resolve()

    expect(lists.stateOf('sc-b')?.items.map((s) => s.name)).toEqual(['B 的方案'])
    expect(lists.stateOf('sc-a')?.items.map((s) => s.name)).toEqual(['A 的方案'])

    // 同一场景连发两次(如重试连点):先发的那次晚到,不得覆盖后发的那次
    void lists.load('sc-c', { force: true })
    void lists.load('sc-c', { force: true })
    calls[3]!.resolve([scheme('new', '新的')])
    await Promise.resolve()
    calls[2]!.resolve([scheme('old', '旧的')])
    await Promise.resolve()
    expect(lists.stateOf('sc-c')?.items.map((s) => s.name)).toEqual(['新的'])
  })

  it('set / forget:宿主自己给一份新清单,或在途的旧请求作废、下次重新取', async () => {
    const calls = deferred()
    const lists = useSchemeLists()

    void lists.load('sc-a')
    lists.set('sc-a', [scheme('mine', '宿主给的')])
    calls[0]!.resolve([scheme('late', '晚到的')])
    await Promise.resolve()
    expect(lists.stateOf('sc-a')?.items.map((s) => s.name)).toEqual(['宿主给的'])

    void lists.load('sc-b')
    lists.forget('sc-b')
    expect(lists.stateOf('sc-b')).toBeNull()
    calls[1]!.resolve([scheme('late', '晚到的')])
    await Promise.resolve()
    expect(lists.stateOf('sc-b')).toBeNull()      // 丢掉之后不被晚到的响应复活
  })
})
