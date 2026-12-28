/**
 * utils/checkCall —— 令牌「检查调用」的纯函数(第五步 5-2;页面稿 P13):curl 示例
 * 只在这里拼,检查调用弹窗与令牌明文弹窗共用;深链地址的形状。
 */
import { describe, it, expect, vi, afterEach } from 'vitest'
import {
  CHECK_CALL_KIND_LABEL, CHECK_CALL_PATH, TOKEN_PLACEHOLDER, buildCurl,
  checkCallHost, placeholderExample,
} from '@/utils/checkCall'
import { tokenCheckCallUrl } from '@/utils/links'

describe('buildCurl', () => {
  it('POST 到 /api/runs,带 Authorization / Content-Type 与单行 JSON 请求体', () => {
    const out = buildCurl('https://gimbal.example', { scenarioId: 'sc-a', schemeId: 'rs-1' }, 'gtk_real')
    expect(out).toBe(
      'curl -X POST https://gimbal.example/api/runs \\\n'
      + '  -H "Authorization: Bearer gtk_real" \\\n'
      + '  -H "Content-Type: application/json" \\\n'
      + `  -d '{"scenarioId":"sc-a","schemeId":"rs-1"}'`)
  })

  it('明文不在手上时是占位符(明文只在签发 / 重新生成的响应里出现一次)', () => {
    expect(buildCurl('https://h', {}, TOKEN_PLACEHOLDER)).toContain(`Bearer ${TOKEN_PLACEHOLDER}`)
    expect(TOKEN_PLACEHOLDER).not.toMatch(/gtk_[A-Za-z0-9_-]{20,}/)
  })
})

describe('checkCallHost', () => {
  afterEach(() => vi.unstubAllGlobals())
  it('浏览器里按当前站点;非浏览器回落到占位符', () => {
    vi.stubGlobal('window', { location: { origin: 'https://gimbal.corp' } })
    expect(checkCallHost()).toBe('https://gimbal.corp')
    vi.stubGlobal('window', { location: { origin: 'null' } })
    expect(checkCallHost()).toBe('https://<gimbal-host>')
    vi.stubGlobal('window', undefined)
    expect(checkCallHost()).toBe('https://<gimbal-host>')
  })
})

describe('placeholderExample / 常量', () => {
  it('标准调用与临时调用的占位形状同后端 check-call 的占位示例;不含任何真值', () => {
    expect(placeholderExample('standard')).toEqual({ scenarioId: 'sc-…', schemeId: '…' })
    expect(placeholderExample('adhoc')).toEqual({
      steps: [{ endpoint: '<系统>.<资源>.<操作>', service: '<身份条目名>', body: { '<字段>': '<值>' } }],
    })
    expect(JSON.stringify(placeholderExample('adhoc'))).not.toMatch(/password|gtk_/)
  })
  it('三种调用都发到 /api/runs;种类名固定', () => {
    expect(CHECK_CALL_PATH).toBe('/api/runs')
    expect(CHECK_CALL_KIND_LABEL).toEqual({ standard: '标准调用', raw: 'RAW', adhoc: '临时调用' })
  })
})

describe('tokenCheckCallUrl', () => {
  it('没给令牌 = pick(到那边选一枚);场景与方案按原样带上并转义', () => {
    expect(tokenCheckCallUrl({ scenarioId: 'sc a', schemeId: 'rs/1' })).toBe(
      '/profile/tokens?checkCall=pick&scenarioId=sc+a&schemeId=rs%2F1')
  })
  it('给了令牌 id 直接打开那一枚;kind 只在给了时带', () => {
    expect(tokenCheckCallUrl({ tokenId: 12, scenarioId: 'sc-a', kind: 'raw' })).toBe(
      '/profile/tokens?checkCall=12&scenarioId=sc-a&kind=raw')
    expect(tokenCheckCallUrl({ tokenId: 3 })).toBe('/profile/tokens?checkCall=3')
  })
})
