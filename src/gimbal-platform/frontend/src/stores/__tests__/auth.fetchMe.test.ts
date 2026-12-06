/**
 * auth store — fetchMe session-invalidation policy (2026-08 pass):
 *   - a definitive 401 clears the session (token really rejected)
 *   - a network error / 5xx does NOT log the user out (transient
 *     backend hiccup must not wipe stored tokens)
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { watch } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import * as authApi from '@/api/auth'

// http.ts 拦截器 reject 的是 ApiError:{ status, code, msg }(无 .response)。
function apiError(status?: number) {
  return Object.assign(new Error('boom'), { status })
}

describe('auth store — fetchMe', () => {
  beforeEach(() => {
    localStorage.clear() // tokens persist across pinia instances — reset
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  function seedToken(store: ReturnType<typeof useAuthStore>) {
    // Bypass localStorage persistence plumbing: set reactive state directly.
    store.accessToken = 'a-token'
    store.refreshToken = 'r-token'
  }

  it('401 clears the session', async () => {
    const store = useAuthStore()
    seedToken(store)
    vi.spyOn(authApi, 'me').mockRejectedValue(apiError(401))

    const out = await store.fetchMe()

    expect(out).toBeNull()
    expect(store.accessToken).toBe('')
    expect(store.refreshToken).toBe('')
  })

  it('network error (no response) keeps the session', async () => {
    const store = useAuthStore()
    seedToken(store)
    vi.spyOn(authApi, 'me').mockRejectedValue(apiError())

    const out = await store.fetchMe()

    expect(out).toBeNull()
    expect(store.accessToken).toBe('a-token')
    expect(store.refreshToken).toBe('r-token')
  })

  it('backend 503 keeps the session', async () => {
    const store = useAuthStore()
    seedToken(store)
    vi.spyOn(authApi, 'me').mockRejectedValue(apiError(503))

    await store.fetchMe()

    expect(store.accessToken).toBe('a-token')
    expect(store.refreshToken).toBe('r-token')
  })

  it('success resolves the user and keeps tokens', async () => {
    const store = useAuthStore()
    seedToken(store)
    const user = { id: 1, username: 'alice'}
    vi.spyOn(authApi, 'me').mockResolvedValue({ user } as never)

    const out = await store.fetchMe()

    expect(out).toEqual(user)
    expect(store.accessToken).toBe('a-token')
    expect(store.currentUser).toEqual(user)
  })

  it('guest (no token) resolves null without calling the API', async () => {
    const store = useAuthStore()
    const meSpy = vi.spyOn(authApi, 'me')

    const out = await store.fetchMe()

    expect(out).toBeNull()
    expect(meSpy).not.toHaveBeenCalled()
  })

  it('退出登录 / 失效清会话时,「我所在的项目」一并清空(不留给下一个账号)', async () => {
    const store = useAuthStore()
    seedToken(store)
    vi.spyOn(authApi, 'me').mockResolvedValue({
      user: { id: 1, username: 'alice' },
      projects: [{ id: 18, name: '默认空间', kind: 'private', role: 'owner' }],
    } as never)
    await store.fetchMe()
    expect(store.projects.map((p) => p.id)).toEqual([18])

    await store.logout()

    expect(store.projects).toEqual([])
    expect(store.currentUser).toBeNull()
  })

  it('clear():先翻游客、再清用户 —— 中间不出现「还没翻游客、用户已清空」(按身份绑定的数据会把它当成一个新身份,带着已清空的令牌去发请求)', () => {
    const store = useAuthStore()
    seedToken(store)
    store.currentUser = { id: 1, username: 'alice' } as never
    store.status = 'authenticated'
    const seen: Array<[string, string | null]> = []
    watch(
      () => [store.status, store.currentUser?.username ?? null] as const,
      ([s, u]) => { seen.push([s, u]) },
      { flush: 'sync' },
    )

    store.clear()

    expect(seen).toEqual([['guest', 'alice'], ['guest', null]])
  })
})
