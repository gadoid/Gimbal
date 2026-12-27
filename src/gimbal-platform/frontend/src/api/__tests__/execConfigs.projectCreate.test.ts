/** P05 切片一(2026-12-26):createProjectExecConfig 的请求体**不带**
 *  scope / projectId —— 后端切片 12 对这两个键一律 422 指路(有后端用例
 *  钉着),此前前端实现多塞了 ``scope:'project'``,真实环境新建必 422
 *  (组件测试 mock 了 API 没暴露)。修正后钉住:路径 = 唯一归属,
 *  systems 透传。
 * P05 切片二:共用编辑器用到的项目变体的改(update)与复制(copy)——
 *  路径 = 唯一归属,请求体与个人面同一个 schema。 */
import { describe, it, expect, vi } from 'vitest'
import http from '@/api/http'
import {
  copyProjectExecConfig, createProjectExecConfig, updateProjectExecConfig,
} from '@/api/execConfigs'

vi.mock('@/api/http', () => ({
  default: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}))
const post = vi.mocked(http, { partial: true }).post as unknown as ReturnType<typeof vi.fn>

describe('api/execConfigs · createProjectExecConfig(切片 12 口径)', () => {
  it('POST /projects/{id}/exec-configs:请求体不带 scope/projectId,systems 透传', async () => {
    post.mockResolvedValue({ data: { id: 1 } })
    await createProjectExecConfig(5, {
      name: '共享配置',
      systems: [{ service: 'pay', bindings: {}, carryOverrides: {} }],
    })
    expect(post).toHaveBeenCalledTimes(1)
    const [url, body] = post.mock.calls[0] as [string, Record<string, unknown>]
    expect(url).toBe('/projects/5/exec-configs')
    expect(body.name).toBe('共享配置')
    expect((body.systems as unknown[]).length).toBe(1)
    expect('scope' in body).toBe(false)
    expect('projectId' in body).toBe(false)
  })
})

describe('api/execConfigs · 项目变体的改 / 复制(P05 共用编辑器)', () => {
  it('updateProjectExecConfig → PATCH /projects/{id}/exec-configs/{cid},请求体原样(含 expectedRevision)', async () => {
    const patch = vi.mocked(http, { partial: true }).patch as unknown as ReturnType<typeof vi.fn>
    patch.mockResolvedValue({ data: { id: 12 } })
    await updateProjectExecConfig(5, 12, { expectedRevision: 3, name: '改过' })
    expect(patch).toHaveBeenCalledTimes(1)
    const [url, body] = patch.mock.calls[0] as [string, Record<string, unknown>]
    expect(url).toBe('/projects/5/exec-configs/12')
    expect(body).toEqual({ expectedRevision: 3, name: '改过' })
  })

  it('copyProjectExecConfig → POST …/copy,只带 name', async () => {
    post.mockClear()
    post.mockResolvedValue({ data: { id: 9 } })
    await copyProjectExecConfig(5, 12, '副本')
    const [url, body] = post.mock.calls[0] as [string, Record<string, unknown>]
    expect(url).toBe('/projects/5/exec-configs/12/copy')
    expect(body).toEqual({ name: '副本' })
  })
})
