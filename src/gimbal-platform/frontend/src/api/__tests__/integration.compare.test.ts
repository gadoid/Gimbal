/** api/integration · 订阅比对读面的请求形状(页面稿 P14;第五步 5-6)。
 *  组件用例钉的是「详情页 / 弹窗拿到比对后怎么画」,这一层钉的是 URL:
 *  只读 GET,打在任务的 subscription/compare 下,回包原样交出。 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import http from '@/api/http'
import { fetchSubscriptionCompare } from '@/api/integration'

vi.mock('@/api/http', () => ({
  default: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}))
const get = vi.mocked(http, { partial: true }).get as unknown as ReturnType<typeof vi.fn>

describe('api/integration · subscription/compare', () => {
  beforeEach(() => get.mockReset())

  it('GET /integration/tasks/{id}/subscription/compare,回包原样交出', async () => {
    const body = {
      subscribed: true, recorded: true, matches: false,
      current: { resolvable: true, fingerprint: 'fp', reason: null },
      consentedAt: '2026-12-29T01:14:00Z',
      holder: { id: 7, name: 'm', prevId: null, prevName: null, movedAt: null },
      latestExecution: null,
      blocks: [{ key: 'cron', label: '触发周期', state: 'same',
        confirmed: '*/5 * * * *', current: '*/5 * * * *' }],
    }
    get.mockResolvedValue({ data: body })
    expect(await fetchSubscriptionCompare(20)).toBe(body)
    expect(get).toHaveBeenCalledTimes(1)
    expect(get).toHaveBeenCalledWith('/integration/tasks/20/subscription/compare')
  })
})
