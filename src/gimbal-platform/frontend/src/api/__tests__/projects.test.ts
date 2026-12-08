/** M2a S1.8:项目区 API 层单测(路径/方法/载荷;http 走 axios mock)。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import http from '@/api/http'
import {
  listProjects, createProject, getProjectContext, addMember, patchMember,
  removeMember, leaveProject, transferMaintenance, platformizeTask, setDefaultSpace,
  getDefaultPrivateSpaceId, transferPrivateSpace, isProjectOut,
  listMemberProjects, joinProject, listMyJoinRequests, withdrawJoinRequest,
  listProjectJoinRequests, approveJoinRequest, rejectJoinRequest,
  getProjectSettings, patchProjectSettings,
  privateSpaceModuleUrl, publicProjectModuleUrl,
  type ProjectCatalogEntry, type ProjectListItem,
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
    // 成员行带 behaviors(切片 3 起目录行没有 behaviors,会被滤掉)
    const space = (id: number, isDefault: boolean) => (
      { id, kind: 'private', isDefault, behaviors: {} })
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

  it('privateSpaceModuleUrl:默认私有空间的模块页;默认位缺失去首个私有空间;没有 / 失败回落项目列表', async () => {
    const space = (id: number, isDefault: boolean) => (
      { id, kind: 'private', isDefault, behaviors: {} })
    mocked.get.mockReset()
    mocked.get
      .mockResolvedValueOnce({ data: [space(9, false), space(55, true), { id: 1, kind: 'public', behaviors: {} }] })
      .mockResolvedValueOnce({ data: [space(8, false), space(9, false)] })
      .mockResolvedValueOnce({ data: [{ id: 1, kind: 'public', behaviors: {} }] })
      .mockRejectedValueOnce(new Error('network'))
    expect(await privateSpaceModuleUrl('scenarios')).toBe('/projects/55/scenarios')
    expect(await privateSpaceModuleUrl('suites')).toBe('/projects/8/suites')
    expect(await privateSpaceModuleUrl('scenarios')).toBe('/projects')
    expect(await privateSpaceModuleUrl('suites')).toBe('/projects')
    expect(mocked.get).toHaveBeenCalledTimes(4)           // 每次现取,不缓存
  })

  it('publicProjectModuleUrl:公共项目的模块页;没有公共项目 / 失败回落项目列表', async () => {
    mocked.get.mockReset()
    mocked.get
      .mockResolvedValueOnce({ data: [{ id: 55, kind: 'private', isDefault: true, behaviors: {} }, { id: 1, kind: 'public', behaviors: {} }] })
      .mockResolvedValueOnce({ data: [] })
      .mockRejectedValueOnce(new Error('network'))
    expect(await publicProjectModuleUrl('suites')).toBe('/projects/1/suites')
    expect(await publicProjectModuleUrl('scenarios')).toBe('/projects')
    expect(await publicProjectModuleUrl('scenarios')).toBe('/projects')
    expect(mocked.get).toHaveBeenCalledTimes(3)           // 现取,不缓存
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

  it('自助退出:POST /projects/{id}/members/leave,不带请求体(授权体系切片 2a,D9)', async () => {
    mocked.post.mockResolvedValue({ status: 204 })
    await leaveProject(7)
    expect(mocked.post).toHaveBeenCalledTimes(1)
    expect(mocked.post).toHaveBeenCalledWith('/projects/7/members/leave')
  })

  it('项目目录:listProjects 原样返回两种行;listMemberProjects 只留带 behaviors 的成员行(切片 3)', async () => {
    const member = { id: 7, name: '我的项目', kind: 'normal', description: '', memberCount: 2,
      myRole: 'member', behaviors: {} }
    const catalog: ProjectCatalogEntry = { id: 9, name: '开放项目', kind: 'normal',
      description: 'd', status: 'active', memberCount: 3, joinMode: 'apply', myRole: null }
    const rows: ProjectListItem[] = [member, catalog]
    expect(isProjectOut(member)).toBe(true)
    expect(isProjectOut(catalog)).toBe(false)
    mocked.get.mockReset()                            // 清掉别的用例留下的 Once 值
    mocked.get.mockResolvedValue({ data: rows })
    expect(await listProjects()).toEqual(rows)          // 目录行不被滤掉
    expect(await listMemberProjects()).toEqual([member])
    expect(mocked.get).toHaveBeenCalledTimes(2)           // 都打在同一个端点上
  })

  it('加入项目:加入入口 / 我的申请 / 撤回 / 裁决面的路径与载荷(切片 3)', async () => {
    const req = { id: 501, projectId: 9, projectName: '开放项目', status: 'pending',
      role: null, reason: '', createdAt: null, decidedAt: null }
    mocked.post.mockReset()
    mocked.get.mockReset()
    mocked.post.mockResolvedValue({ data: { projectId: 9, outcome: 'joined' } })
    expect(await joinProject(9)).toEqual({ projectId: 9, outcome: 'joined' })
    expect(mocked.post).toHaveBeenCalledWith('/project-join-requests', { projectId: 9 })

    mocked.get.mockResolvedValue({ data: [req] })
    expect(await listMyJoinRequests()).toEqual([req])
    expect(mocked.get).toHaveBeenCalledWith('/project-join-requests')

    mocked.get.mockResolvedValue({ data: [{ ...req, userId: 2, username: 'bob', displayName: 'Bob' }] })
    await listProjectJoinRequests(9)
    expect(mocked.get).toHaveBeenCalledWith('/projects/9/join-requests')

    // 批准:不传角色 = 后端默认的只读成员,请求体是空对象(不是 undefined)
    mocked.post.mockResolvedValue({ data: { ...req, status: 'approved', role: 'member' } })
    await approveJoinRequest(9, 501)
    expect(mocked.post).toHaveBeenLastCalledWith(
      '/projects/9/join-requests/501/approve', {})
    await approveJoinRequest(9, 501, 'member')
    expect(mocked.post).toHaveBeenLastCalledWith(
      '/projects/9/join-requests/501/approve', { role: 'member' })

    // 驳回:理由可不带
    mocked.post.mockResolvedValue({ data: { ...req, status: 'rejected', reason: '人满了' } })
    await rejectJoinRequest(9, 501, '人满了')
    expect(mocked.post).toHaveBeenLastCalledWith(
      '/projects/9/join-requests/501/reject', { reason: '人满了' })
    await rejectJoinRequest(9, 501)
    expect(mocked.post).toHaveBeenLastCalledWith('/projects/9/join-requests/501/reject', {})

    mocked.post.mockResolvedValue({ data: { ...req, status: 'withdrawn' } })
    await withdrawJoinRequest(501)
    expect(mocked.post).toHaveBeenCalledWith('/project-join-requests/501/withdraw')
  })

  it('设置接口带 joinMode:读面原样回;写面只带 joinMode 时请求体只有它(切片 3)', async () => {
    mocked.get.mockReset()
    mocked.patch.mockReset()
    mocked.get.mockResolvedValue({ data: { projectId: 7, defaultEnvironmentId: null,
      defaultEnvironmentName: null, joinMode: 'direct' } })
    expect((await getProjectSettings(7)).joinMode).toBe('direct')
    mocked.patch.mockResolvedValue({ data: {} })
    await patchProjectSettings(7, { joinMode: 'apply' })
    expect(mocked.patch).toHaveBeenCalledWith('/projects/7/settings', { joinMode: 'apply' })
    await patchProjectSettings(7, { defaultEnvironmentId: 4, joinMode: 'direct' })
    expect(mocked.patch).toHaveBeenLastCalledWith(
      '/projects/7/settings', { defaultEnvironmentId: 4, joinMode: 'direct' })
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
