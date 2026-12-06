/**
 * http.ts — shared axios instance with auth + 401-refresh handling.
 *
 * - baseURL '/api' — the Vite dev proxy forwards to http://127.0.0.1:8000.
 * - Request interceptor pulls the access token from the Pinia auth store
 *   lazily (so module load order doesn't bite us).
 * - Response interceptor: on 401, attempt ONE refresh-token replay;
 *   on refresh failure, clear auth + redirect to /login.
 * - Surface FastAPI's {code, msg} error shape directly so the UI layer
 *   can format/translate without re-parsing.
 */
import axios, { AxiosError, AxiosRequestConfig, AxiosResponse } from 'axios'
import { useAuthStore } from '@/stores/auth'
import router from '@/router'
// 评审五轮 P2-7:错误形状单源上提 httpError.ts(零依赖可单测消费真实
// 模块);此处转发导出,既有 ``from '@/api/http'`` 调用点不受影响。
import { ApiError, httpStatusOf } from './httpError'
import { loginLocation } from '@/utils/login-redirect'

export { ApiError, httpStatusOf }
export type { ApiErrorPayload } from './httpError'

interface ApiErrorPayload {
  code?: number
  msg?: string
  detail?: { code?: number | string; msg?: string; message?: string } | string
}

function extractErrorPayload(err: AxiosError): ApiErrorPayload {
  const data = err.response?.data
  if (data && typeof data === 'object') {
    return data as ApiErrorPayload
  }
  return {}
}

function summarizeValidationErrors(
  detail: unknown[],
): { code: number; msg: string } {
  // Pydantic v2: detail is an array of {type, loc, msg, input, ctx}.
  // Surface up to 3 field-level errors so the user can see what's wrong.
  const parts: string[] = []
  for (const item of detail) {
    if (!item || typeof item !== 'object') continue
    const loc = Array.isArray((item as { loc?: unknown }).loc)
      ? ((item as { loc: unknown[] }).loc as unknown[])
          .filter((p) => p !== 'body')
          .join('.')
      : ''
    const msg = (item as { msg?: string }).msg || ''
    parts.push(loc ? `${loc}: ${msg}` : msg)
    if (parts.length >= 3) break
  }
  return {
    code: 422,
    msg: parts.length ? parts.join('; ') : '请求参数校验失败',
  }
}

function normalizeError(err: AxiosError): ApiError {
  const status = err.response?.status ?? 0
  const payload = extractErrorPayload(err)
  // FastAPI HTTPException(detail={code, msg}) surfaces as {detail: {code, msg}}
  const detail = payload.detail
  let code: number | string = 0
  let msg = err.message || 'Network error'
  if (Array.isArray(detail)) {
    // Pydantic ValidationError → 422 {detail: [{loc, msg, type, ...}]}
    const v = summarizeValidationErrors(detail)
    code = v.code
    msg = v.msg
  } else if (detail && typeof detail === 'object') {
    // 数值码(平台信封)与字符串码(query-views 域错误码)都透传 —
    // 字符串码是 §7.5 降级判定面(error.code === 'sut_auth_expired')。
    code = typeof detail.code === 'number' || typeof detail.code === 'string'
      ? detail.code
      : code
    // 平台错误信封字段是 {code, message};msg 兼容旧格式兜底。
    msg = detail.message ?? detail.msg ?? msg
    return new ApiError(status, code, msg, detail)
  } else if (typeof detail === 'string') {
    msg = detail
  } else if (typeof payload.code === 'number') {
    code = payload.code
    msg = payload.msg ?? msg
  }
  return new ApiError(status, code, msg)
}

// httpStatusOf 定义随 ApiError 上提 httpError.ts(顶部转发导出)。

const http = axios.create({
  baseURL: '/api',
  timeout: 30000,
})

// ── Request: inject Bearer token ────────────────────────────────
http.interceptors.request.use((config) => {
  try {
    const auth = useAuthStore()
    if (auth.accessToken) {
      config.headers = config.headers ?? {}
      ;(config.headers as Record<string, string>).Authorization =
        `Bearer ${auth.accessToken}`
    }
  } catch {
    // Pinia not installed yet — leave header absent.
  }
  return config
})

// ── Response: refresh-once on 401 ───────────────────────────────
//
// Refresh lives on the auth store (not a module-level singleton) so the
// lifecycle is owned by the same Pinia instance that owns the tokens.
// Concurrent 401s share one in-flight refresh via the store's
// ``refreshOnce()``; subsequent calls await the same promise.


http.interceptors.response.use(
  (resp: AxiosResponse) => resp,
  async (err: AxiosError) => {
    const original = err.config as (AxiosRequestConfig & { _retry?: boolean }) | undefined
    const status = err.response?.status
    // The refresh call itself must never trigger another refresh: the
    // inner 401 would await refreshOnce() → which returns the very same
    // in-flight outer promise (its finally only runs after resolution)
    // → self-deadlock, the original request hangs forever and the user
    // is never logged out.
    const isRefreshCall =
      !!original && typeof original.url === 'string' && original.url.includes('/auth/refresh')

    if (status === 401 && original && !original._retry && !isRefreshCall) {
      original._retry = true
      const auth = useAuthStore()
      // 这次 401 是不是「结束了一个还在的会话」:处理它的时候令牌还在 = 是。
      // 会话已经不在了(登出刚清、更早到的 401 已清)的 401 只是余波:不清
      // (本就是空的)、不跳、不记回跳地址 —— 记下的会是上一个账号所在的
      // 页面,换账号登录后就把人带回那儿。回跳带账号,只对当时那个账号生效。
      const live = !!auth.accessToken
      const owner = auth.currentUser?.username
      const fresh = await auth.refreshOnce()
      if (fresh) {
        original.headers = original.headers ?? {}
        ;(original.headers as Record<string, string>).Authorization = `Bearer ${fresh}`
        return http.request(original)
      }
      // refresh failed — clear + redirect.  Both are idempotent:
      // ``auth.clear()`` is a no-op on an already-cleared store; the
      // path check guards against duplicate ``router.replace`` calls.
      try {
        auth.clear()
      } catch {
        // ignore
      }
      if (live && router.currentRoute.value.path !== '/login') {
        router.replace(loginLocation(router.currentRoute.value.fullPath, owner))
      }
    }

    return Promise.reject(normalizeError(err))
  },
)


export default http
