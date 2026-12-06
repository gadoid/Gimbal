/**
 * http.ts — 401 拦截器的「清会话 + 跳登录页」。
 *
 * 钉住:
 * - 结束了一个还在的会话的 401(令牌在、刷新不成):清会话,跳登录页并记下
 *   回跳地址;回跳带账号(redirect_for)—— 那是「这个账号会话中断时所在的页」;
 * - 会话已经不在了的 401(登出刚清、更早的 401 已清):只当余波 —— 不跳、不记
 *   回跳。记下来就会在换账号登录后把人带回上一个账号所在的项目;
 * - 已经在登录页上:不重复跳;
 * - 刷新成功:带新令牌重放原请求,会话不动。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { AxiosError, type AxiosAdapter, type InternalAxiosRequestConfig } from 'axios'
import { createPinia, setActivePinia } from 'pinia'
import http from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { refresh } from '@/api/auth'

const { replace, currentRoute } = vi.hoisted(() => ({
  replace: vi.fn(),
  currentRoute: {
    value: { path: '/projects/26/overview', fullPath: '/projects/26/overview' },
  },
}))
vi.mock('@/router', () => ({ default: { replace, currentRoute } }))
vi.mock('@/api/auth', () => ({ refresh: vi.fn(), me: vi.fn(), login: vi.fn(), register: vi.fn() }))

const PROJECT_PAGE = '/projects/26/overview'

function signIn(username = 'alice', withRefreshToken = false): void {
  const auth = useAuthStore()
  auth.accessToken = 'tok'
  auth.refreshToken = withRefreshToken ? 'r1' : ''
  auth.status = 'authenticated'
  auth.currentUser = { id: 1, username, display_name: username } as never
}

function unauthorized(config: InternalAxiosRequestConfig): AxiosError {
  return new AxiosError('Request failed with status code 401', '401', config, undefined, {
    data: { detail: { code: 401, msg: '未认证' } },
    status: 401, statusText: 'Unauthorized', headers: {}, config,
  })
}

/** 之后每个请求都以 401 失败(响应拦截器照常走) */
function always401(): void {
  const adapter: AxiosAdapter = (config) => Promise.reject(unauthorized(config))
  http.defaults.adapter = adapter
}

const call = () => http.get('/projects/26/context').catch(() => undefined)

beforeEach(() => {
  setActivePinia(createPinia())
  replace.mockClear()
  currentRoute.value = { path: PROJECT_PAGE, fullPath: PROJECT_PAGE }
  vi.mocked(refresh).mockReset()
})

describe('http — 401:清会话 + 跳登录页', () => {
  it('结束了一个还在的会话:清会话,跳登录页,回跳地址带上账号', async () => {
    signIn('alice')
    always401()
    await call()
    const auth = useAuthStore()
    expect(auth.accessToken).toBe('')
    expect(auth.currentUser).toBeNull()
    expect(replace).toHaveBeenCalledTimes(1)
    expect(replace).toHaveBeenCalledWith({ path: '/login', query: {
      redirect: PROJECT_PAGE, redirect_for: 'alice' } })
  })

  it('会话已经不在了(登出刚清):不跳、不记回跳 —— 那是上一个账号所在的页面', async () => {
    signIn('alice')
    await useAuthStore().logout()
    always401()
    await call()
    expect(replace).not.toHaveBeenCalled()
  })

  it('并发 401:跳登录页的几份都是同一目的地;会话清了之后才到的余波不再跳', async () => {
    signIn('alice')
    always401()
    await Promise.all([call(), call()])
    const expected = { path: '/login', query: { redirect: PROJECT_PAGE, redirect_for: 'alice' } }
    // 两个都是在会话还在时到达的:各跳一次,同一目的地(幂等)
    expect(replace.mock.calls.length).toBeGreaterThanOrEqual(1)
    for (const c of replace.mock.calls) expect(c[0]).toEqual(expected)

    replace.mockClear()
    await call()                                   // 会话已清之后的余波
    expect(replace).not.toHaveBeenCalled()
  })

  it('已经在登录页上:不重复跳', async () => {
    signIn('alice')
    currentRoute.value = { path: '/login', fullPath: '/login?redirect=%2Fhome' }
    always401()
    await call()
    expect(useAuthStore().accessToken).toBe('')    // 会话照清
    expect(replace).not.toHaveBeenCalled()
  })

  it('身份快照里没有用户名:回跳地址不带账号', async () => {
    signIn('alice')
    useAuthStore().currentUser = null
    always401()
    await call()
    expect(replace).toHaveBeenCalledWith({ path: '/login', query: { redirect: PROJECT_PAGE } })
  })

  it('刷新成功:带新令牌重放原请求,会话不动、不跳登录页', async () => {
    signIn('alice', true)
    vi.mocked(refresh).mockResolvedValue({
      access_token: 'fresh', refresh_token: 'r2',
      user: { id: 1, username: 'alice', display_name: 'Alice' },
    } as never)
    const seenAuth: string[] = []
    const adapter: AxiosAdapter = (config) => {
      seenAuth.push(String(config.headers?.Authorization ?? ''))
      if (seenAuth.length === 1) return Promise.reject(unauthorized(config))
      return Promise.resolve({
        data: { ok: true }, status: 200, statusText: 'OK', headers: {}, config,
      })
    }
    http.defaults.adapter = adapter
    const resp = await http.get('/projects/26/context')
    expect(resp.data).toEqual({ ok: true })
    expect(seenAuth).toEqual(['Bearer tok', 'Bearer fresh'])
    expect(useAuthStore().accessToken).toBe('fresh')
    expect(replace).not.toHaveBeenCalled()
  })
})
