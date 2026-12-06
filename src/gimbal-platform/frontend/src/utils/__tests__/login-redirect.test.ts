/**
 * login-redirect — 登录后回跳地址的口径。
 *
 * 钉住:不带账号的回跳谁登录都跳(深链接);带账号的只对同一个账号生效
 * (会话中断时记下的页面属于当时的账号,换一个人登录落 /home);回跳只认
 * 站内路径;没有回跳落 /home。
 */
import { describe, it, expect } from 'vitest'
import {
  HOME_PATH, LOGIN_PATH, REDIRECT_FOR_QUERY, REDIRECT_QUERY,
  loginLocation, resolveLoginRedirect,
} from '@/utils/login-redirect'

describe('loginLocation — 会话中断时跳登录页的地址', () => {
  it('回跳地址 + 账号', () => {
    expect(loginLocation('/projects/26/overview', 'alice')).toEqual({
      path: LOGIN_PATH,
      query: { [REDIRECT_QUERY]: '/projects/26/overview', [REDIRECT_FOR_QUERY]: 'alice' },
    })
  })

  it('没有用户名(身份快照缺位):不带账号', () => {
    expect(loginLocation('/home', null).query).toEqual({ [REDIRECT_QUERY]: '/home' })
    expect(loginLocation('/home', undefined).query).toEqual({ [REDIRECT_QUERY]: '/home' })
  })

  it('不是站内路径:不记回跳', () => {
    expect(loginLocation('https://evil.example/x', 'alice')).toEqual({ path: LOGIN_PATH, query: {
      [REDIRECT_FOR_QUERY]: 'alice' } })
    expect(loginLocation('//evil.example/x', 'alice').query[REDIRECT_QUERY]).toBeUndefined()
  })
})

describe('resolveLoginRedirect — 登录成功后去哪', () => {
  it('没有回跳 → /home', () => {
    expect(resolveLoginRedirect({}, 'alice')).toBe(HOME_PATH)
    expect(resolveLoginRedirect({ [REDIRECT_QUERY]: '' }, 'alice')).toBe(HOME_PATH)
  })

  it('不带账号的回跳(路由守卫记的深链接)→ 谁登录都跳回去', () => {
    expect(resolveLoginRedirect({ [REDIRECT_QUERY]: '/scenarios/mine' }, 'alice'))
      .toBe('/scenarios/mine')
    expect(resolveLoginRedirect({ [REDIRECT_QUERY]: '/scenarios/mine' }, 'bob'))
      .toBe('/scenarios/mine')
    expect(resolveLoginRedirect({ [REDIRECT_QUERY]: '/scenarios/mine' }, null))
      .toBe('/scenarios/mine')
  })

  it('带账号的回跳:同一个账号跳回去,别的账号落 /home', () => {
    const query = { [REDIRECT_QUERY]: '/projects/26/overview', [REDIRECT_FOR_QUERY]: 'alice' }
    expect(resolveLoginRedirect(query, 'alice')).toBe('/projects/26/overview')
    expect(resolveLoginRedirect(query, 'bob')).toBe(HOME_PATH)
    expect(resolveLoginRedirect(query, undefined)).toBe(HOME_PATH)
    // 大小写不混:账号名区分大小写
    expect(resolveLoginRedirect(query, 'Alice')).toBe(HOME_PATH)
  })

  it('回跳只认站内路径:外站、协议相对、非字符串一律 /home', () => {
    expect(resolveLoginRedirect({ [REDIRECT_QUERY]: 'https://evil.example' }, 'alice')).toBe(HOME_PATH)
    expect(resolveLoginRedirect({ [REDIRECT_QUERY]: '//evil.example/x' }, 'alice')).toBe(HOME_PATH)
    expect(resolveLoginRedirect({ [REDIRECT_QUERY]: 'javascript:alert(1)' }, 'alice')).toBe(HOME_PATH)
    expect(resolveLoginRedirect({ [REDIRECT_QUERY]: ['/a', '/b'] }, 'alice')).toBe(HOME_PATH)
    expect(resolveLoginRedirect({ [REDIRECT_QUERY]: 42 }, 'alice')).toBe(HOME_PATH)
  })
})
