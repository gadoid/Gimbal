/**
 * useProjectNames — 项目名表的重拉(新建 / 改名 / 删除 / 转移项目之后)。
 *
 * 表每个身份只拉一次(换了账号才清表重拉);项目有增删改时由改动处调
 * refreshProjectNames()。钉住:
 * - 重拉之后新项目的名字立刻解析得到(此前:新建完点收藏,顶栏标签挂着
 *   「项目 #26」,要刷新页面才出名字);
 * - 新表落地前旧名照旧(不闪「项目 #id」);
 * - 早于改动发出的在飞请求落地作废,不覆盖新表;
 * - 游客不发请求;重拉失败旧表不动,之后有人要名字时再试;
 * - 重拉在途时换了账号:上一个账号那一份不写表;
 * - 换了账号、新账号的表没拉到,再换回来:重新拉(清表时一并撤掉「已拉成」)。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { flushPromises } from '@vue/test-utils'
import { refreshProjectNames, useProjectNames } from '@/composables/useProjectNames'
import { listProjects } from '@/api/projects'
import { useAuthStore } from '@/stores/auth'

vi.mock('@/api/projects', () => ({ listProjects: vi.fn() }))

type Row = { id: number; name: string }
/** 名表只读 id 与 name;夹具不必凑齐整行 */
const rows = (list: Row[]) => list as never

function signIn(username: string): void {
  const auth = useAuthStore()
  auth.accessToken = 'tok'
  auth.status = 'authenticated'
  auth.currentUser = { id: 1, username, display_name: username } as never
}

/** 让下一份表停在半空;返回放行函数(给行、等它落地) */
function deferRows(): (list: Row[]) => Promise<void> {
  let land!: (list: Row[]) => void
  vi.mocked(listProjects).mockReturnValueOnce(
    new Promise((resolve) => { land = resolve }) as never)
  return async (list: Row[]) => {
    land(list)
    await flushPromises()
  }
}

beforeEach(() => {
  setActivePinia(createPinia())
  // 表是模块级的:新建的 store 状态是 unknown(身份键会记成 '?',照旧发请求),
  // 先按游客归零 —— 不接着上一条用例留下的「表是某个账号的」,也不让它多发请求
  useAuthStore().status = 'guest'
  void useProjectNames()
  vi.mocked(listProjects).mockReset()
})

describe('useProjectNames — 项目名表重拉', () => {
  it('新建项目后重拉:新项目的名字立刻解析得到', async () => {
    signIn('alice')
    vi.mocked(listProjects).mockResolvedValueOnce(rows([{ id: 25, name: '甲' }]))
    const { nameOf } = useProjectNames()
    await flushPromises()
    expect(nameOf(26)).toBe('项目 #26')                  // 表里还没有它

    vi.mocked(listProjects).mockResolvedValueOnce(rows([
      { id: 25, name: '甲' }, { id: 26, name: '新项目' }]))
    await refreshProjectNames()
    expect(nameOf(26)).toBe('新项目')
    expect(listProjects).toHaveBeenCalledTimes(2)
  })

  it('重拉不先清表:新表落地前旧名照旧(不闪「项目 #id」)', async () => {
    signIn('alice')
    vi.mocked(listProjects).mockResolvedValueOnce(rows([{ id: 25, name: '甲' }]))
    const { nameOf } = useProjectNames()
    await flushPromises()

    const land = deferRows()
    const refreshing = refreshProjectNames()
    await flushPromises()
    expect(nameOf(25)).toBe('甲')                        // 在途:旧名还在
    await land([{ id: 25, name: '乙' }])
    await refreshing
    expect(nameOf(25)).toBe('乙')
  })

  it('重拉作废早于改动发出的在飞请求:后到的旧表不覆盖新表', async () => {
    signIn('alice')
    const landStale = deferRows()                        // 改动之前发出的那一份
    const { nameOf } = useProjectNames()
    vi.mocked(listProjects).mockResolvedValueOnce(rows([{ id: 26, name: '新项目' }]))
    await refreshProjectNames()
    expect(nameOf(26)).toBe('新项目')

    await landStale([{ id: 25, name: '旧表' }])          // 旧请求这才落地
    expect(nameOf(26)).toBe('新项目')
    expect(nameOf(25)).toBe('项目 #25')
  })

  it('游客不重拉:不发请求', async () => {
    await refreshProjectNames()
    expect(listProjects).not.toHaveBeenCalled()
  })

  it('重拉失败:旧表原样留着;下一次有人要名字时再试', async () => {
    signIn('alice')
    vi.mocked(listProjects).mockResolvedValueOnce(rows([{ id: 25, name: '甲' }]))
    const { nameOf } = useProjectNames()
    await flushPromises()

    vi.mocked(listProjects).mockRejectedValueOnce(new Error('boom'))
    await refreshProjectNames()
    expect(nameOf(25)).toBe('甲')

    vi.mocked(listProjects).mockResolvedValueOnce(rows([{ id: 25, name: '乙' }]))
    void useProjectNames()
    await flushPromises()
    expect(nameOf(25)).toBe('乙')
  })

  it('重拉在途时换了账号:上一个账号那一份落地不写表', async () => {
    signIn('alice')
    vi.mocked(listProjects).mockResolvedValueOnce(rows([{ id: 25, name: '甲' }]))
    const { nameOf } = useProjectNames()
    await flushPromises()

    const landAlice = deferRows()
    void refreshProjectNames()
    signIn('bob')
    vi.mocked(listProjects).mockResolvedValueOnce(rows([{ id: 99, name: '乙的项目' }]))
    await useProjectNames()
    await flushPromises()
    expect(nameOf(99)).toBe('乙的项目')

    await landAlice([{ id: 25, name: '甲' }])
    expect(nameOf(25)).toBe('项目 #25')
    expect(nameOf(99)).toBe('乙的项目')
  })

  it('换了账号、新账号的表没拉到,再换回来:重新拉(空表不算「已拉成」)', async () => {
    signIn('alice')
    vi.mocked(listProjects).mockResolvedValueOnce(rows([{ id: 25, name: '甲' }]))
    const { nameOf } = useProjectNames()
    await flushPromises()
    expect(nameOf(25)).toBe('甲')

    signIn('bob')
    vi.mocked(listProjects).mockRejectedValueOnce(new Error('boom'))
    void useProjectNames()
    await flushPromises()
    expect(nameOf(25)).toBe('项目 #25')                  // bob 看不见 alice 的名字

    signIn('alice')                                      // bob 这一份没拉到就换回来
    vi.mocked(listProjects).mockResolvedValueOnce(rows([{ id: 25, name: '甲' }]))
    void useProjectNames()
    await flushPromises()
    expect(nameOf(25)).toBe('甲')
  })
})
