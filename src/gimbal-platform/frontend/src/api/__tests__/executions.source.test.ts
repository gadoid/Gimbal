/** api/executions · 执行来源筛与新读面的请求形状(页面稿 P15;第五步 5-5)。
 *  列表页用例钉的是「传给 listExecutions 的参数」,这一层钉的是 query 串怎么拼:
 *  sourceType 是 camelCase 别名(与 projectId 同一写法),不带就不出现。 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import http from '@/api/http'
import { getExecutionContext, getRerunPreview, listExecutions } from '@/api/executions'

vi.mock('@/api/http', () => ({
  default: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}))
const get = vi.mocked(http, { partial: true }).get as unknown as ReturnType<typeof vi.fn>

describe('api/executions · sourceType', () => {
  beforeEach(() => get.mockReset())

  it('带 sourceType → query 里是 camelCase 的 sourceType', async () => {
    get.mockResolvedValue({ data: { items: [], total: 0, page: 1, pageSize: 10, failedTotal: 0 } })
    await listExecutions({ page: 1, pageSize: 10, sourceType: 'ad_hoc' })
    const [url, config] = get.mock.calls[0] as unknown as [string, { params: Record<string, unknown> }]
    expect(url).toBe('/executions')
    expect(config.params.sourceType).toBe('ad_hoc')
    expect(config.params).not.toHaveProperty('source_type')
  })

  it('不带 sourceType → query 里没有它', async () => {
    get.mockResolvedValue({ data: { items: [], total: 0, page: 1, pageSize: 10, failedTotal: 0 } })
    await listExecutions({ page: 1 })
    const config = get.mock.calls[0][1] as { params: Record<string, unknown> }
    expect(config.params.sourceType).toBeUndefined()
  })

  it('重跑前说明与执行上下文各打各的只读端点', async () => {
    get.mockResolvedValue({ data: {} })
    await getRerunPreview(5)
    await getExecutionContext(5)
    expect(get.mock.calls.map((c) => c[0])).toEqual([
      '/executions/5/rerun-preview', '/executions/5/context'])
  })
})
