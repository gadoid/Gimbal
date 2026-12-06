/** M2a S1.8:项目区 API 层单测(路径/方法/载荷;http 走 axios mock)。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import http from '@/api/http'
import {
  listProjects, createProject, getProjectContext, addMember, patchMember,
  removeMember, transferMaintenance, platformizeTask, setDefaultSpace,
  getDefaultPrivateSpaceId, transferPrivateSpace,
} from '@/api/projects'

vi.mock('@/api/http', () => ({
  default: {
    get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(),
  },
}))
const mocked = vi.mocked(http, { partial: true }) as unknown as {
  get: ReturnType<typeof vi.fn>
  post: ReturnType<typeof vi.fn>
  patch: ReturnType<typeof vi.fn>
  delete: ReturnType<typeof vi.fn>
}

describe('api/projects', () => {
  beforeEach(() => { vi.clearAllMocks() })

  it('listProjects → GET /projects', async () => {
    mocked.get.mockResolvedValue({ data: [] })
    await listProjects()
    expect(mocked.get).toHaveBeenCalledWith('/projects')
  })

  it('getProjectContext → GET /projects/{id}/context(UPC M4 切片 10)', async () => {
    mocked.get.mockResolvedValue({ data: { id: 7 } })
    await getProjectContext(7)
    expect(mocked.get).toHaveBeenCalledWith('/projects/7/context')
  })

  it('createProject 携带 firstAdminUserId', async () => {
    mocked.post.mockResolvedValue({ data: { id: 1 } })
    await createProject({ name: 'p', firstAdminUserId: 3 })
    expect(mocked.post).toHaveBeenCalledWith('/projects', {
      name: 'p', firstAdminUserId: 3 })
  })

  it('createProject 私有空间:带 kind=private,没有 firstAdminUserId(§4)', async () => {
    mocked.post.mockResolvedValue({ data: { id: 1 } })
    await createProject({ name: 's', description: 'd', kind: 'private' })
    expect(mocked.post).toHaveBeenCalledTimes(1)
    const [url, body] = mocked.post.mock.calls[0]!
    expect(url).toBe('/projects')
    expect(body).toEqual({ name: 's', description: 'd', kind: 'private' })
  })

  it('setDefaultSpace → POST /projects/{id}/set-default', async () => {
    mocked.post.mockResolvedValue({ data: { id: 7, isDefault: true } })
    const out = await setDefaultSpace(7)
    expect(mocked.post).toHaveBeenCalledWith('/projects/7/set-default')
    expect(out).toEqual({ id: 7, isDefault: true })
  })

  it('transferPrivateSpace → POST /projects/{id}/transfer {toUserId};204 不回项目体', async () => {
    mocked.post.mockResolvedValue({})            // 204:没有响应体
    const out = await transferPrivateSpace(7, 9)
    expect(mocked.post).toHaveBeenCalledWith('/projects/7/transfer', { toUserId: 9 })
    expect(out).toBeUndefined()
  })

  it('getDefaultPrivateSpaceId 每次现取、不缓存:默认位切换后拿到的是新的', async () => {
    const space = (id: number, isDefault: boolean) => ({ id, kind: 'private', isDefault })
    mocked.get
      .mockResolvedValueOnce({ data: [space(55, true), space(56, false)] })
      .mockResolvedValueOnce({ data: [space(55, false), space(56, true)] })
    expect(await getDefaultPrivateSpaceId()).toBe(55)
    expect(await getDefaultPrivateSpaceId()).toBe(56)
    expect(mocked.get).toHaveBeenCalledTimes(2)
    // 没有默认空间 = §4 契约违例,不吞
    mocked.get.mockResolvedValueOnce({ data: [space(55, false)] })
    await expect(getDefaultPrivateSpaceId()).rejects.toThrow('默认私有空间不存在')
  })

  it('成员面:add/patch/remove 路径与载荷', async () => {
    mocked.post.mockResolvedValue({ data: {} })
    mocked.patch.mockResolvedValue({ data: {} })
    mocked.delete.mockResolvedValue({})
    await addMember(7, { userId: 5, role: 'admin' })
    expect(mocked.post).toHaveBeenCalledWith('/projects/7/members',
      { userId: 5, role: 'admin' })
    await patchMember(7, 5, 'member')
    expect(mocked.patch).toHaveBeenCalledWith(
      '/projects/7/members/5', { role: 'member' })
    await removeMember(7, 5)
    expect(mocked.delete).toHaveBeenCalledWith('/projects/7/members/5')
  })

  it('transferMaintenance / platformizeTask(S1-e / D9)', async () => {
    mocked.post.mockResolvedValue({ data: { transferredTo: 9 } })
    await transferMaintenance('scenarios', 'sc-x-public', 9)
    expect(mocked.post).toHaveBeenCalledWith(
      '/scenarios/sc-x-public/transfer', { toUserId: 9 })
    await platformizeTask(12)
    expect(mocked.post).toHaveBeenCalledWith(
      '/integration/tasks/12/platformize')
  })
})
