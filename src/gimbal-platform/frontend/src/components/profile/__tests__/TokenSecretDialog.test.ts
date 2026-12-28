/** TokenSecretDialog —— 调用示例(第五步 5-2;页面稿 P13)。示例不再是写在模板里的
 *  一段静态 curl,改由 utils/checkCall.ts 的生成器拼(与「检查调用」弹窗同一个):
 *  主机按当前站点、请求体是标准调用的占位形状、明文令牌只在签发 / 重新生成的
 *  这一次出现时才进示例。 */
import { describe, it, expect, vi, afterEach } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import TokenSecretDialog from '@/components/profile/TokenSecretDialog.vue'
import { buildCurl, checkCallHost, placeholderExample, TOKEN_PLACEHOLDER } from '@/utils/checkCall'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() },
}))

const mounted: VueWrapper[] = []
afterEach(() => {
  mounted.forEach((w) => w.unmount())
  document.body.innerHTML = ''
})

async function mountSecret(props: Record<string, unknown>) {
  const w = mount(TokenSecretDialog, {
    props: { open: true, title: '签发令牌', ...props },
    attachTo: document.body,
  })
  mounted.push(w)
  await flushPromises()
  return document.body.textContent ?? ''
}

describe('TokenSecretDialog — 调用示例', () => {
  it('明文在手:示例 = 同一生成器拼出的标准调用 curl(当前站点 + 明文 + 占位请求体)', async () => {
    const text = await mountSecret({ token: 'gtk_plain_secret_0000000000' })
    const sample = buildCurl(checkCallHost(), placeholderExample('standard'), 'gtk_plain_secret_0000000000')
    expect(text).toContain(sample)
    expect(sample).toContain(`curl -X POST ${window.location.origin}/api/runs`)
    expect(sample).toContain('"scenarioId":"sc-…"')
    expect(sample).not.toContain('steps')          // 标准调用的示例,不是临时调用
  })

  it('没有明文可写(缺省)时是占位符,不把 undefined 拼进示例', async () => {
    const text = await mountSecret({ token: null })
    expect(text).toContain(buildCurl(checkCallHost(), placeholderExample('standard'), TOKEN_PLACEHOLDER))
    expect(text).not.toContain('undefined')
  })
})
