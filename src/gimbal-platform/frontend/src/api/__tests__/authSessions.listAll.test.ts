/** api/auth_sessions · listAll 取全量(2026-12-26 第二轮评审 P2-05;台账 §3.173)。
 *  名义上是「全量」,此前只取第一页(后端单页上限 200)—— 换绑弹窗拿它当
 *  预演池,跨环境同名账户落在下一页时,多候选被误判成唯一候选。 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import http from '@/api/http'
import { listAll } from '@/api/auth_sessions'
import type { AuthSession } from '@/api/auth_sessions'

vi.mock('@/api/http', () => ({
  default: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}))
const get = vi.mocked(http, { partial: true }).get as unknown as ReturnType<typeof vi.fn>

const row = (id: number): AuthSession => ({
  id, system: 'fin', envId: 1, username: `u${id}`, token_type: 'Bearer',
  expires_in: 7200, created_at: '', updated_at: '', password_masked: 'x',
} as unknown as AuthSession)
const pageOf = (all: AuthSession[], page: number, size = 200) => ({
  data: {
    items: all.slice((page - 1) * size, page * size), total: all.length,
    page, page_size: size, tokenTypeCounts: {},
  },
})

describe('api/auth_sessions · listAll', () => {
  beforeEach(() => get.mockReset())

  it('多于 200 个账户:按页取到 total 为止(每页 200),顺序保持', async () => {
    const all = Array.from({ length: 450 }, (_, i) => row(i + 1))
    get.mockImplementation(async (_url: string, config?: { params?: { page?: number } }) =>
      pageOf(all, config?.params?.page ?? 1))
    const rows = await listAll()
    expect(rows).toHaveLength(450)
    expect(rows[0]!.id).toBe(1)
    expect(rows[449]!.id).toBe(450)
    expect(get).toHaveBeenCalledTimes(3)
    expect(get.mock.calls.map((c) => (c[1] as { params: { page: number } }).params.page))
      .toEqual([1, 2, 3])
  })

  it('一页装得下只发一个请求;任何一页失败整体失败,不交出半份清单', async () => {
    const all = Array.from({ length: 300 }, (_, i) => row(i + 1))
    get.mockResolvedValueOnce(pageOf([row(1)], 1))
    expect((await listAll()).map((r) => r.id)).toEqual([1])
    expect(get).toHaveBeenCalledTimes(1)

    get.mockResolvedValueOnce(pageOf(all, 1)).mockRejectedValueOnce(new Error('boom'))
    await expect(listAll()).rejects.toThrow('boom')
  })

  it('清单完整性(2026-12-26 第三轮评审 P2-03):同一账户出现在两页(分页边界上排序键全相等)→ 整体失败,不交出带重复的清单', async () => {
    const first = Array.from({ length: 200 }, (_, i) => row(i + 1))
    get.mockImplementation(async (_url: string, config?: { params?: { page?: number } }) => ({
      data: { ...pageOf([], 1).data, total: 201,
              items: config?.params?.page === 1 ? first : [row(1)] },
    }))
    await expect(listAll()).rejects.toThrow()
  })

  it('清单完整性:声明的 total 与实际取到的条数对不上(少一个)→ 整体失败,不交出缺行的清单', async () => {
    const first = Array.from({ length: 200 }, (_, i) => row(i + 1))
    get.mockImplementation(async (_url: string, config?: { params?: { page?: number } }) => ({
      data: { ...pageOf([], config?.params?.page ?? 1).data, total: 201,
              items: config?.params?.page === 1 ? first : [] },
    }))
    await expect(listAll()).rejects.toThrow()
  })
})
