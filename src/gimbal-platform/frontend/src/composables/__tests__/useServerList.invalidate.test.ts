/**
 * useServerList 切片 9 防乱序(UPC M4)—— invalidate 机制钉子。
 *
 * 计划锚点(docs/upc-m3-closeout-m4-plan.md §三、切片 9):
 *  「useServerList.invalidate() 在参数变更时立即递增 seq、取消防抖,
 *    数据清空/保留由调用方指定,卸载取消在飞请求。」
 * 验收:
 *  「B 已选而未发请求时 A 返回;A₁→B→A₂ 回到同一 ID。旧成功、失败及
 *    完成回调均不得改 items、total、loading、error、URL 或提示。」
 *
 * 逐条钉住:
 *  1. B 已选而 B 的拉取还在防抖窗口内未发时,A₁ 的响应才返回 → 旧成功
 *     回调零写入(items/total/error 不动、loading 不动、URL 不 replace、
 *     提示不弹);B 的拉取随后正常发出并落地;
 *  2. A₁→B→A₂ 回跳同 ID:B 的请求从未发出,A₂ 重新拉取;迟到的 A₁
 *     响应在 A₂ 落地之后到达,不得覆盖任何状态(「回到同一 ID」);
 *  3. 旧失败回调:error 不写、提示不弹、loading 不动(含 B 落地后晚拒);
 *  4. invalidate() 默认保留数据,{ clear: true } 由调用方指定清空
 *     (items/total/error),并取消挂起防抖;
 *  5. 卸载取消在飞:挂起防抖不再发,卸载后落地的响应零写入。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { mount } from '@vue/test-utils'
import {
  useServerList, type PageEnvelope, type ServerListParams, type UseServerList,
} from '@/composables/useServerList'

const routerReplace = vi.hoisted(() => vi.fn())
const routeQuery = vi.hoisted(() => ({}) as Record<string, string>)

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return {
    ...actual,
    useRoute: () => ({ query: routeQuery }),
    useRouter: () => ({ replace: routerReplace }),
  }
})

vi.mock('@/utils/errorFallback', () => ({ showError: vi.fn() }))
import { showError } from '@/utils/errorFallback'

type Page = PageEnvelope<unknown>
type FetchFn = (
  p: ServerListParams & { page: number; page_size: number },
) => Promise<Page>

/** 手控时序的 fetch:每次调用压进一个 deferred,测试自行 resolve/reject。 */
const gates: Array<{ resolve: (v: Page) => void; reject: (e: unknown) => void }> = []
function gatedFetch() {
  return vi.fn(
    (_p: ServerListParams & { page: number; page_size: number }): Promise<Page> => {
      let resolve!: (v: Page) => void
      let reject!: (e: unknown) => void
      const p = new Promise<Page>((res, rej) => { resolve = res; reject = rej })
      gates.push({ resolve, reject })
      return p
    },
  )
}

function env(items: unknown[], total = items.length): Page {
  return { items, total, page: 1, pageSize: 20 }
}

function mountList(
  fetch: FetchFn,
  params: () => ServerListParams,
  opts: { syncUrl?: boolean; debounceMs?: number } = {},
) {
  let list!: UseServerList
  const w = mount(defineComponent({
    setup() {
      list = useServerList<unknown, ServerListParams>({ fetch, params, ...opts })
      return () => h('div')
    },
  }))
  return { w, list }
}

describe('useServerList 切片 9 防乱序(invalidate)', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    gates.length = 0
    routerReplace.mockClear()
    vi.mocked(showError).mockClear()
    window.scrollTo = vi.fn()
  })
  afterEach(() => { vi.useRealTimers() })

  it('B 已选而未发请求时 A 返回:B 的请求不发出,A₂ 重拉回同一 ID', async () => {
    const q = ref('')
    const fetch = gatedFetch()
    const { list } = mountList(fetch, () => ({ q: q.value || undefined }),
      { syncUrl: true })

    q.value = 'A'
    await vi.advanceTimersByTimeAsync(400) // A₁ 正常拉取并落地
    expect(fetch).toHaveBeenCalledTimes(1)
    gates[0].resolve(env(['a1', 'a2'], 2))
    await vi.advanceTimersByTimeAsync(0)
    expect(routerReplace).toHaveBeenLastCalledWith({ query: { q: 'A' } })

    q.value = 'BX' // B 已选,B 的拉取尚在防抖窗口内未发
    await vi.advanceTimersByTimeAsync(0)
    expect(fetch).toHaveBeenCalledTimes(1)

    q.value = 'A' // 窗口内 A 返回
    await vi.advanceTimersByTimeAsync(400)
    expect(fetch).toHaveBeenCalledTimes(2)
    expect(fetch.mock.calls[1]?.[0]).toMatchObject({ q: 'A', page: 1 })
    expect(fetch.mock.calls.every((c) => c[0]?.q === 'A')).toBe(true)

    gates[1].resolve(env(['a2-1', 'a2-2'], 2))
    await vi.advanceTimersByTimeAsync(0)
    expect(list.items.value).toEqual(['a2-1', 'a2-2']) // 回到同一 ID(A 的新数据)
    expect(list.total.value).toBe(2)
    expect(list.loading.value).toBe(false)
    expect(list.error.value).toBeNull()
    expect(routerReplace).toHaveBeenLastCalledWith({ query: { q: 'A' } }) // URL 回 A
  })

  it('B 已选而未发请求时 A₁ 响应才返回:旧成功回调零写入', async () => {
    const id = ref('')
    const fetch = gatedFetch()
    const { list } = mountList(fetch, () => ({ id: id.value || undefined }))

    id.value = 'A'
    await vi.advanceTimersByTimeAsync(400) // A₁ 在飞
    expect(list.loading.value).toBe(true)

    id.value = 'B' // 参数变更:立即失效(seq 递增 + 防抖重挂)
    await vi.advanceTimersByTimeAsync(0)
    gates[0].resolve(env(['a1'], 99)) // 迟到的 A₁ 成功响应
    await vi.advanceTimersByTimeAsync(0)
    expect(list.items.value).toEqual([]) // 不写 items
    expect(list.total.value).toBe(0) // 不写 total
    expect(list.loading.value).toBe(true) // 旧完成回调不动 loading(B 未落)
    expect(list.error.value).toBeNull()
    expect(routerReplace).not.toHaveBeenCalled() // 不写 URL
    expect(showError).not.toHaveBeenCalled() // 不弹提示

    await vi.advanceTimersByTimeAsync(400) // B 的拉取正常发出并落地
    expect(fetch).toHaveBeenCalledTimes(2)
    gates[1].resolve(env(['b1'], 1))
    await vi.advanceTimersByTimeAsync(0)
    expect(list.items.value).toEqual(['b1'])
    expect(list.loading.value).toBe(false)
  })

  it('A₁→B→A₂ 回到同一 ID:迟到的 A₁ 响应在 A₂ 落地后到达不得覆盖', async () => {
    const id = ref('')
    const fetch = gatedFetch()
    const { list } = mountList(fetch, () => ({ id: id.value || undefined }))

    id.value = 'A'
    await vi.advanceTimersByTimeAsync(400) // A₁ 在飞(一直不落)
    id.value = 'B'
    await vi.advanceTimersByTimeAsync(0)
    id.value = 'A' // A₂ 同 ID 回跳
    await vi.advanceTimersByTimeAsync(400)
    expect(fetch).toHaveBeenCalledTimes(2)
    gates[1].resolve(env(['a2'], 7)) // A₂ 先落地
    await vi.advanceTimersByTimeAsync(0)
    expect(list.items.value).toEqual(['a2'])
    expect(list.loading.value).toBe(false)

    gates[0].resolve(env(['a1-stale'], 99)) // 迟到的 A₁ 后到
    await vi.advanceTimersByTimeAsync(0)
    expect(list.items.value).toEqual(['a2']) // 不覆盖 items
    expect(list.total.value).toBe(7) // 不覆盖 total
    expect(list.loading.value).toBe(false) // 旧完成回调不动 loading
    expect(list.error.value).toBeNull()
    expect(showError).not.toHaveBeenCalled()
  })

  it('旧失败回调(B 未发时 A₁ 失败):error 不写、提示不弹、loading 不动', async () => {
    const id = ref('')
    const fetch = gatedFetch()
    const { list } = mountList(fetch, () => ({ id: id.value || undefined }))

    id.value = 'A'
    await vi.advanceTimersByTimeAsync(400) // A₁ 在飞
    id.value = 'B'
    await vi.advanceTimersByTimeAsync(0)
    gates[0].reject(new Error('boom')) // B 未发时 A₁ 失败
    await vi.advanceTimersByTimeAsync(0)
    expect(list.error.value).toBeNull() // 不写 error
    expect(showError).not.toHaveBeenCalled() // 不弹提示
    expect(list.loading.value).toBe(true) // 旧完成回调不动 loading

    await vi.advanceTimersByTimeAsync(400)
    gates[1].resolve(env(['b1'], 1))
    await vi.advanceTimersByTimeAsync(0)
    expect(list.items.value).toEqual(['b1'])
    expect(list.error.value).toBeNull()
    expect(list.loading.value).toBe(false)
  })

  it('旧失败回调(B 落地后 A₁ 晚拒):error 不写、提示不弹、loading 不动', async () => {
    const id = ref('')
    const fetch = gatedFetch()
    const { list } = mountList(fetch, () => ({ id: id.value || undefined }))

    id.value = 'A'
    await vi.advanceTimersByTimeAsync(400) // A₁ 在飞(一直不落)
    id.value = 'B'
    await vi.advanceTimersByTimeAsync(400)
    gates[1].resolve(env(['b1'], 1)) // B 落地
    await vi.advanceTimersByTimeAsync(0)
    expect(list.items.value).toEqual(['b1'])
    expect(list.loading.value).toBe(false)

    gates[0].reject(new Error('late-boom')) // A₁ 此时才失败
    await vi.advanceTimersByTimeAsync(0)
    expect(list.error.value).toBeNull()
    expect(showError).not.toHaveBeenCalled()
    expect(list.loading.value).toBe(false) // 旧完成回调不动 loading
    expect(list.items.value).toEqual(['b1'])
  })

  it('invalidate 数据清空/保留由调用方指定,并取消挂起防抖', async () => {
    const id = ref('')
    const fetch = gatedFetch()
    const { list } = mountList(fetch, () => ({ id: id.value || undefined }))

    id.value = 'A'
    await vi.advanceTimersByTimeAsync(400)
    gates[0].resolve(env(['a1', 'a2'], 2))
    await vi.advanceTimersByTimeAsync(0)
    expect(list.items.value).toEqual(['a1', 'a2'])

    list.invalidate() // 默认:保留旧数据
    expect(list.items.value).toEqual(['a1', 'a2'])
    expect(list.total.value).toBe(2)

    id.value = 'P' // 挂起一个防抖
    await vi.advanceTimersByTimeAsync(0)
    list.invalidate() // 取消防抖:P 的拉取不再发
    await vi.advanceTimersByTimeAsync(400)
    expect(fetch).toHaveBeenCalledTimes(1)

    list.invalidate({ clear: true }) // 调用方指定清空
    expect(list.items.value).toEqual([])
    expect(list.total.value).toBe(0)

    list.reload() // 清空后显式重拉仍正常
    gates[1].resolve(env(['fresh'], 1))
    await vi.advanceTimersByTimeAsync(0)
    expect(list.items.value).toEqual(['fresh'])

    list.reload()
    gates[2].reject(new Error('boom'))
    await vi.advanceTimersByTimeAsync(0)
    expect(list.error.value).toBe('boom')
    list.invalidate() // 默认:error 也保留
    expect(list.error.value).toBe('boom')
    list.invalidate({ clear: true }) // 清空含 error
    expect(list.error.value).toBeNull()
  })

  it('卸载取消在飞:挂起防抖不发,卸载后落地的响应零写入', async () => {
    const q = ref('')
    const fetch = gatedFetch()
    const { w, list } = mountList(fetch, () => ({ q: q.value || undefined }),
      { syncUrl: true })

    q.value = 'A'
    await vi.advanceTimersByTimeAsync(400) // A 在飞
    expect(list.loading.value).toBe(true)

    w.unmount() // 卸载:取消在飞(seq 作废回调)
    gates[0].resolve(env(['ghost'], 9))
    await vi.advanceTimersByTimeAsync(0)
    expect(list.items.value).toEqual([]) // 零写入
    expect(list.total.value).toBe(0)
    expect(list.loading.value).toBe(true) // 旧完成回调不动 loading
    expect(list.error.value).toBeNull()
    expect(routerReplace).not.toHaveBeenCalled()
    expect(showError).not.toHaveBeenCalled()

    q.value = 'Z' // 卸载后动参数:watcher 已停,零拉取
    await vi.advanceTimersByTimeAsync(400)
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('页码非 1 时参数变更:立即失效回页 1 直拉(不等防抖)', async () => {
    const id = ref('')
    const fetch = gatedFetch()
    const { list } = mountList(fetch, () => ({ id: id.value || undefined }))

    id.value = 'A'
    await vi.advanceTimersByTimeAsync(400)
    gates[0].resolve(env(Array.from({ length: 60 }, (_, i) => `r${i}`), 60))
    await vi.advanceTimersByTimeAsync(0)

    list.setPage(3)
    await vi.advanceTimersByTimeAsync(0)
    expect(fetch).toHaveBeenCalledTimes(2)
    expect(fetch.mock.calls[1]?.[0]).toMatchObject({ page: 3 })
    gates[1].resolve(env(Array.from({ length: 20 }, (_, i) => `p3-${i}`), 60))
    await vi.advanceTimersByTimeAsync(0)

    id.value = 'B' // 参数变更:立即失效 + 回页 1 直拉
    await vi.advanceTimersByTimeAsync(0)
    await vi.advanceTimersByTimeAsync(0)
    expect(fetch).toHaveBeenCalledTimes(3)
    expect(fetch.mock.calls[2]?.[0]).toMatchObject({ id: 'B', page: 1 })
    gates[2].resolve(env(['b'], 1))
    await vi.advanceTimersByTimeAsync(0)
    expect(list.page.value).toBe(1)
    expect(list.items.value).toEqual(['b'])
  })
})
