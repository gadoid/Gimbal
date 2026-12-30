/**
 * project store — 切片 10 ProjectContext 钉子(UPC M4)。
 *
 * 计划锚点(docs/upc-m3-closeout-m4-plan.md §三、切片 10):
 *  「getProjectContext 与 stores/project.ts 按项目缓存,每次请求带 seq;
 *    切项目立即清旧展示,切换/卸载取消在飞。重新进入项目一律重取
 *    context;当前授权请求成功前,不渲染该项目的任何缓存内容……失效与
 *    否按请求寻址的对象和结构化错误码判定:项目级失效只有 404 not_found
 *    (project 寻址);其余一律局部处理不清项目、不清草稿;401 归全局
 *    拦截器;身份变化(guest / 换用户)全清 context 与 draft store。」
 *
 * 验收逐条:
 *  - 同项目撤权后重新进入、换账号后相同深链接进入:旧操作面/受限列表/
 *    草稿/错误态不闪现(重进一律重取 + ready 前读不到缓存);
 *  - 单步无权、对象删除、模块能力未开、成员角色不足都不清项目不清草稿;
 *  - 停留页面期间被移出项目:project 寻址 404 not_found 即进错误态;
 *  - 401 不进局部分支;身份变化全清。
 *
 * 注:本仓库是新建模块(无旧实现可对照),切片 9 的「旧代码上真实失败」
 * 回归钉验证不适用 —— 以下用例即行为钉子本身。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { nextTick } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { ApiError } from '@/api/httpError'
import { useAuthStore } from '@/stores/auth'
import { useScenarioDraftStore } from '@/stores/scenario-draft'
import { useProjectStore } from '@/stores/project'
import type { ProjectContext } from '@/api/projects'

/** 手控时序的 context 拉取:每次调用压进一个 deferred。 */
const gates: Array<{ resolve: (v: ProjectContext) => void; reject: (e: unknown) => void }> = []

vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  getProjectContext: vi.fn(
    (_id: number): Promise<ProjectContext> => {
      let resolve!: (v: ProjectContext) => void
      let reject!: (e: unknown) => void
      const p = new Promise<ProjectContext>((res, rej) => { resolve = res; reject = rej })
      gates.push({ resolve, reject })
      return p
    },
  ),
}))

function ctxOf(id: number, name: string): ProjectContext {
  return {
    id, uid: `pc-${id}`, kind: 'normal', name, isDefault: false, status: 'active',
    effectivePermissions: { 'project.read': true },
    capabilities: { scenario: true },
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
  }
}

function apiErr(status: number, code: string): ApiError {
  return new ApiError(status, code, `${status} ${code}`)
}

type DraftSnapshot = Parameters<ReturnType<typeof useScenarioDraftStore>['setDraft']>[0]
function draftOf(): DraftSnapshot {
  return { definition: {}, orchestration: {}, scenarioId: null } as unknown as DraftSnapshot
}

function login(username: string): void {
  useAuthStore().setMe({
    user: { id: 1, username, display_name: username, role: 'user', is_active: true } as never,
    capabilities: [],
  })
}

/** 进入并等到 ready(拉取成功落地)。 */
async function enterReady(store: ReturnType<typeof useProjectStore>, id: number, name = 'P'): Promise<void> {
  store.enter(id)
  await vi.waitFor(() => expect(gates.length).toBeGreaterThanOrEqual(1))
  gates[gates.length - 1]!.resolve(ctxOf(id, name))
  await vi.waitFor(() => expect(store.entryOf(id)?.state).toBe('ready'))
}

describe('project store — 切片 10 ProjectContext', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    gates.length = 0
    login('alice')
  })

  it('首次进入:授权请求成功前读不到任何缓存内容,成功后 ready', async () => {
    const store = useProjectStore()
    store.enter(7)
    expect(store.currentEntry?.state).toBe('loading')
    expect(store.currentContext).toBeNull() // 不渲染缓存(首次无缓存,但契约即此门)

    gates[0]!.resolve(ctxOf(7, 'Alpha'))
    await vi.waitFor(() => expect(store.currentEntry?.state).toBe('ready'))
    expect(store.currentContext?.name).toBe('Alpha')
    expect(store.currentId).toBe(7)
  })

  it('项目内停留零重取:重复 enter 同一项目视为停留,不发新请求', async () => {
    const store = useProjectStore()
    await enterReady(store, 7)
    store.enter(7) // 项目内页签切换等
    expect(gates.length).toBe(1)
    expect(store.currentEntry?.state).toBe('ready')
  })

  it('切项目立即清旧展示:A ready 后进 B,B ready 前 currentContext 为 null', async () => {
    const store = useProjectStore()
    await enterReady(store, 7, 'Alpha')
    expect(store.currentContext?.name).toBe('Alpha')

    store.enter(8)
    expect(store.currentId).toBe(8)
    expect(store.currentEntry?.state).toBe('loading')
    expect(store.currentContext).toBeNull() // 立即清旧展示:读不到 A 的任何内容

    gates[1]!.resolve(ctxOf(8, 'Beta'))
    await vi.waitFor(() => expect(store.currentEntry?.state).toBe('ready'))
    expect(store.currentContext?.name).toBe('Beta')
  })

  it('切换取消在飞:A 在飞时切到 B,A 迟到响应零写入', async () => {
    const store = useProjectStore()
    store.enter(7)
    await vi.waitFor(() => expect(gates.length).toBe(1))
    store.enter(8) // 切换:A 的在飞作废
    gates[1]!.resolve(ctxOf(8, 'Beta'))
    await vi.waitFor(() => expect(store.currentEntry?.state).toBe('ready'))
    gates[0]!.resolve(ctxOf(7, 'Ghost')) // A 迟到
    await nextTick()
    expect(store.entryOf(7)?.context).toBeNull() // 零写入
    expect(store.entryOf(7)?.state).toBe('loading') // 旧完成回调不动状态
    expect(store.currentContext?.name).toBe('Beta')
  })

  it('解绑取消在飞:leave 后落地的响应零写入', async () => {
    const store = useProjectStore()
    store.enter(7)
    await vi.waitFor(() => expect(gates.length).toBe(1))
    store.leave()
    expect(store.currentId).toBe(7) // 最近项目保留供全局侧栏
    gates[0]!.resolve(ctxOf(7, 'Ghost'))
    await nextTick()
    expect(store.entryOf(7)?.context).toBeNull()
    expect(store.currentContext).toBeNull()
  })

  it('离开项目路由保留最近项目上下文供全局侧栏', async () => {
    const store = useProjectStore()
    await enterReady(store, 7, 'Alpha')
    store.leave()
    expect(store.currentId).toBe(7)
    expect(store.currentContext?.name).toBe('Alpha')
  })

  it('重进一律重取:从全局页切回同一项目发新请求,ready 前旧缓存不闪现', async () => {
    const store = useProjectStore()
    await enterReady(store, 7, 'Alpha')
    store.leave()
    expect(store.currentContext?.name).toBe('Alpha')
    store.enter(7)
    await vi.waitFor(() => expect(gates.length).toBe(2))
    expect(store.currentEntry?.state).toBe('loading')
    expect(store.currentContext).toBeNull() // 重进授权完成前不展示旧缓存

    gates[1]!.resolve(ctxOf(7, 'Alpha-fresh'))
    await vi.waitFor(() => expect(store.currentEntry?.state).toBe('ready'))
    expect(store.currentContext?.name).toBe('Alpha-fresh')
  })

  it('重进的迟到旧响应零写入:A₁ 在 A₂ 落地后到达不覆盖', async () => {
    const store = useProjectStore()
    store.enter(7)
    await vi.waitFor(() => expect(gates.length).toBe(1))
    store.leave()
    store.enter(7) // A₂
    await vi.waitFor(() => expect(gates.length).toBe(2))
    gates[1]!.resolve(ctxOf(7, 'A2'))
    await vi.waitFor(() => expect(store.currentEntry?.state).toBe('ready'))
    gates[0]!.resolve(ctxOf(7, 'A1-stale'))
    await nextTick()
    expect(store.currentContext?.name).toBe('A2') // 旧成功回调不覆盖
  })

  it('同项目撤权后重新进入:context 拉取 404 not_found → 项目错误态且清草稿', async () => {
    const store = useProjectStore()
    const drafts = useScenarioDraftStore()
    await enterReady(store, 7)
    drafts.setDraft(draftOf(), 7)

    store.leave()
    store.enter(7) // 撤权后重新进入
    await vi.waitFor(() => expect(gates.length).toBe(2))
    gates[1]!.reject(apiErr(404, 'not_found'))
    await vi.waitFor(() => expect(store.currentEntry?.state).toBe('error'))
    expect(store.currentEntry?.errorKind).toBe('project')
    expect(store.currentContext).toBeNull()
    expect(drafts.draft).toBeNull() // 项目级失效:该项目草稿一并清
  })

  it('停留页面期间被移出:project 寻址 404 not_found → 失效 context/模块数据/草稿并进错误态', async () => {
    const store = useProjectStore()
    const drafts = useScenarioDraftStore()
    await enterReady(store, 7)
    store.putModule(7, 'scenarios', { items: ['s1'] })
    drafts.setDraft(draftOf(), 7)
    expect(store.moduleOf(7, 'scenarios')).toEqual({ items: ['s1'] })

    store.reportFailure(7, apiErr(404, 'not_found'), 'project') // 列表/计数一返回即失效
    expect(store.currentEntry?.state).toBe('error')
    expect(store.currentEntry?.errorKind).toBe('project')
    expect(store.currentContext).toBeNull() // context 失效
    expect(store.moduleOf(7, 'scenarios')).toBeUndefined() // 模块数据一并失效
    expect(drafts.draft).toBeNull() // 草稿清除
  })

  it('局部不清矩阵:能力未开/操作级/对象级/业务 404 都不清项目、不清草稿', async () => {
    const cases: Array<[ApiError, 'project' | 'object', string]> = [
      [apiErr(403, 'capability_forbidden'), 'project', '模块能力未开(Public 默认环境/项目 ExecConfig)'],
      [apiErr(403, 'not_project_admin'), 'project', '成员角色不足(操作级)'],
      [apiErr(404, 'not_found'), 'object', '对象删除(资源寻址)'],
      [apiErr(403, 'capability_forbidden'), 'object', '对象级 403'],
      [apiErr(404, 'environment_not_found'), 'project', '项目路径写请求的业务 404'],
    ]
    for (const [err, scope, label] of cases) {
      setActivePinia(createPinia())
      gates.length = 0
      login('alice')
      const store = useProjectStore()
      const drafts = useScenarioDraftStore()
      await enterReady(store, 7)
      store.putModule(7, 'scenarios', { items: ['s1'] })
      drafts.setDraft(draftOf(), 7)

      store.reportFailure(7, err, scope)
      expect(store.currentEntry?.state, label).toBe('ready') // 不进错误态
      expect(store.currentContext?.name, label).toBe('P') // 不清 context
      expect(store.moduleOf(7, 'scenarios'), label).toEqual({ items: ['s1'] }) // 不清模块数据
      expect(drafts.draft, label).not.toBeNull() // 不清草稿
    }
  })

  it('401 不进局部分支:仓库不动状态(登录失效归全局拦截器)', async () => {
    const store = useProjectStore()
    const drafts = useScenarioDraftStore()
    await enterReady(store, 7)
    drafts.setDraft(draftOf(), 7)

    store.reportFailure(7, apiErr(401, 'unauthorized'), 'project')
    expect(store.currentEntry?.state).toBe('ready')
    expect(store.currentContext?.name).toBe('P')
    expect(drafts.draft).not.toBeNull()
  })

  it('身份回到 guest:全部项目 context 与草稿一并清空', async () => {
    const store = useProjectStore()
    const drafts = useScenarioDraftStore()
    await enterReady(store, 7)
    drafts.setDraft(draftOf(), 7)

    useAuthStore().clear() // 登出/刷新失败/fetchMe 401 都经它
    await nextTick()
    expect(store.currentId).toBeNull()
    expect(store.entryOf(7)).toBeUndefined() // 全部项目 context 清空
    expect(store.currentContext).toBeNull()
    expect(drafts.draft).toBeNull() // draft store 一并清空
  })

  it('换用户:相同深链接进入前全清,旧项目内容与草稿不闪现', async () => {
    const store = useProjectStore()
    const drafts = useScenarioDraftStore()
    await enterReady(store, 7, 'Alpha')
    drafts.setDraft(draftOf(), 7)

    login('bob') // 换账号(setMe 与 auth.clear 同一身份变化面)
    await nextTick()
    expect(store.entryOf(7)).toBeUndefined()
    expect(drafts.draft).toBeNull()

    // bob 用相同深链接进入:重取,ready 前读不到 alice 的任何缓存
    store.enter(7)
    await vi.waitFor(() => expect(gates.length).toBe(2))
    expect(store.currentEntry?.state).toBe('loading')
    expect(store.currentContext).toBeNull()
    gates[1]!.resolve(ctxOf(7, 'Alpha-for-bob'))
    await vi.waitFor(() => expect(store.currentEntry?.state).toBe('ready'))
    expect(store.currentContext?.name).toBe('Alpha-for-bob')
  })

  it('草稿归属定点:失效 A 不动归属 B 与无归属的草稿', async () => {
    const store = useProjectStore()
    const drafts = useScenarioDraftStore()
    await enterReady(store, 7)
    await enterReady(store, 8)
    drafts.setDraft(draftOf(), 8) // 归属 B
    const personal = draftOf()
    drafts.setDraft(personal) // 无归属(个人空间草稿),随后重建归属 B 的
    drafts.setDraft(draftOf(), 8)

    store.reportFailure(7, apiErr(404, 'not_found'), 'project') // A 失效
    expect(store.entryOf(7)?.state).toBe('error')
    expect(drafts.draft).not.toBeNull() // B 的草稿不动
    expect(drafts.draftProjectId).toBe(8)

    store.reportFailure(8, apiErr(404, 'not_found'), 'project')
    expect(drafts.draft).toBeNull() // B 失效才清 B 的草稿

    // 无归属草稿:项目级失效不清,身份变化清
    drafts.setDraft(personal)
    store.reportFailure(7, apiErr(404, 'not_found'), 'project')
    expect(drafts.draft).not.toBeNull()
    useAuthStore().clear()
    await nextTick()
    expect(drafts.draft).toBeNull()
  })

  it('项目级失效取消在飞:失效后落地的 context 响应零写入', async () => {
    const store = useProjectStore()
    store.enter(7)
    await vi.waitFor(() => expect(gates.length).toBe(1))
    store.reportFailure(7, apiErr(404, 'not_found'), 'project') // 停留期间失效
    expect(store.currentEntry?.state).toBe('error')
    gates[0]!.resolve(ctxOf(7, 'Ghost')) // 在飞响应此时才落地
    await nextTick()
    expect(store.entryOf(7)?.context).toBeNull() // seq 已作废,零写入
    expect(store.currentEntry?.state).toBe('error')
  })
})

describe('project store — 项目视角跨全局页延续(release / resume)', () => {
  const KEY = 'chrome.last-project:v1'

  beforeEach(() => {
    setActivePinia(createPinia())
    gates.length = 0
    sessionStorage.clear()
    login('alice')
  })

  it('enter 写入本标签页记忆;release(进工作台)退出项目视角并清记忆', async () => {
    const store = useProjectStore()
    await enterReady(store, 7, 'Alpha')
    expect(sessionStorage.getItem(KEY)).toBe('7')

    store.leave()
    expect(store.currentId).toBe(7) // 只解绑:全局页仍延续
    store.release()
    expect(store.currentId).toBeNull()
    expect(store.layoutBound).toBe(false)
    expect(store.currentContext).toBeNull()
    expect(sessionStorage.getItem(KEY)).toBeNull()
  })

  it('release 取消在飞:随后落地的响应零写入', async () => {
    const store = useProjectStore()
    store.enter(7)
    await vi.waitFor(() => expect(gates.length).toBe(1))
    store.release()
    gates[0]!.resolve(ctxOf(7, 'Ghost'))
    await nextTick()
    expect(store.entryOf(7)?.context).toBeNull()
    expect(store.currentId).toBeNull()
  })

  it('resume:currentId 为空(刷新后)→ 读记忆恢复,不绑 Layout;resuming 在途、落地后清', async () => {
    const store = useProjectStore()
    sessionStorage.setItem(KEY, '7')
    store.resume()
    expect(store.currentId).toBe(7)
    expect(store.layoutBound).toBe(false)
    expect(store.resuming).toBe(7)
    expect(store.currentContext).toBeNull() // 授权成功前不渲染缓存
    await vi.waitFor(() => expect(gates.length).toBe(1))
    gates[0]!.resolve(ctxOf(7, 'Alpha'))
    await vi.waitFor(() => expect(store.currentContext?.name).toBe('Alpha'))
    expect(store.resuming).toBeNull()
  })

  it('resume(显式 id):切到该项目并改写记忆;同一项目已就绪 → 不动', async () => {
    const store = useProjectStore()
    await enterReady(store, 7, 'Alpha')
    store.leave()

    store.resume(8)
    expect(store.currentId).toBe(8)
    expect(sessionStorage.getItem(KEY)).toBe('8')
    expect(store.currentContext).toBeNull() // 切项目立即清旧展示
    await vi.waitFor(() => expect(gates.length).toBe(2))
    gates[1]!.resolve(ctxOf(8, 'Beta'))
    await vi.waitFor(() => expect(store.currentContext?.name).toBe('Beta'))
    expect(store.resuming).toBeNull()

    const before = gates.length
    store.resume(8) // 已就绪:不发请求
    expect(gates.length).toBe(before)
  })

  it('resume 悬挂续拉:leave 取消在飞后停在 loading,全局页上 resume 续拉而不是干等', async () => {
    const store = useProjectStore()
    store.enter(7)
    await vi.waitFor(() => expect(gates.length).toBe(1))
    store.leave() // 在飞被取消:停在 loading
    expect(store.entryOf(7)?.state).toBe('loading')

    store.resume()
    expect(store.resuming).toBe(7)
    await vi.waitFor(() => expect(gates.length).toBe(2))
    gates[1]!.resolve(ctxOf(7, 'Alpha'))
    await vi.waitFor(() => expect(store.currentContext?.name).toBe('Alpha'))
    expect(store.resuming).toBeNull()
  })

  it('resume 幂等:恢复在途 / 已就绪 / Layout 自己的在途 → 都不重复发请求', async () => {
    const store = useProjectStore()
    sessionStorage.setItem(KEY, '7')
    store.resume()
    await vi.waitFor(() => expect(gates.length).toBe(1))
    store.resume() // 恢复在途
    expect(gates.length).toBe(1)

    gates[0]!.resolve(ctxOf(7, 'Alpha'))
    await vi.waitFor(() => expect(store.currentContext?.name).toBe('Alpha'))
    store.resume() // 已就绪
    expect(gates.length).toBe(1)

    store.enter(8) // Layout 自己的在途(layoutBound = true)
    await vi.waitFor(() => expect(gates.length).toBe(2))
    store.resume(8)
    expect(gates.length).toBe(2)
  })

  it('resume 失败:resuming 清、进错误态;身份变化清记忆', async () => {
    const store = useProjectStore()
    sessionStorage.setItem(KEY, '7')
    store.resume()
    await vi.waitFor(() => expect(gates.length).toBe(1))
    gates[0]!.reject(new Error('boom'))
    await vi.waitFor(() => expect(store.currentEntry?.state).toBe('error'))
    expect(store.resuming).toBeNull()
    expect(store.currentContext).toBeNull()

    login('bob')
    await nextTick()
    expect(store.currentId).toBeNull()
    expect(sessionStorage.getItem(KEY)).toBeNull()
  })

    it('无记忆且无最近项目:resume 什么都不做', () => {
      const store = useProjectStore()
      store.resume()
      expect(store.currentId).toBeNull()
      expect(gates.length).toBe(0)
    })
  })

  describe('reload(项目内属性在页面上被改动之后原位重取)', () => {
    // 本组挂在顶层 describe 之外(文件尾部独立成组):重置要自己带
    beforeEach(() => {
      setActivePinia(createPinia())
      gates.length = 0
      login('alice')
    })

    it('就绪态原位重拉:在途期间仍是 ready、旧 context 仍可读(模块不闪骨架)', async () => {
      const store = useProjectStore()
      await enterReady(store, 7, 'Alpha')
      const reloading = store.reload()
      await vi.waitFor(() => expect(gates.length).toBe(2))
      expect(store.currentEntry?.state).toBe('ready')
      expect(store.currentContext?.name).toBe('Alpha')
      gates[1]!.resolve({ ...ctxOf(7, 'Alpha'), isDefault: true })
      await reloading
      expect(store.currentEntry?.state).toBe('ready')
      expect(store.currentContext?.isDefault).toBe(true)
    })

    it('重取期间项目被移除(404 not_found):进项目级失效错误态', async () => {
      const store = useProjectStore()
      await enterReady(store, 7, 'Alpha')
      const reloading = store.reload()
      await vi.waitFor(() => expect(gates.length).toBe(2))
      gates[1]!.reject(apiErr(404, 'not_found'))
      await reloading
      expect(store.currentEntry?.state).toBe('error')
      expect(store.currentEntry?.errorKind).toBe('project')
      expect(store.currentContext).toBeNull()
    })

    it('重取遇到非失效错误(5xx):进错误态但不清草稿;随后 reload 可恢复', async () => {
      const store = useProjectStore()
      await enterReady(store, 7, 'Alpha')
      const drafts = useScenarioDraftStore()
      drafts.setDraft(draftOf(), 7)
      const first = store.reload()
      await vi.waitFor(() => expect(gates.length).toBe(2))
      gates[1]!.reject(new Error('boom'))
      await first
      expect(store.currentEntry?.state).toBe('error')
      expect(store.currentEntry?.errorKind).toBeNull()
      expect(store.currentContext).toBeNull()
      expect(drafts.draft).not.toBeNull()
      const second = store.reload()
      await vi.waitFor(() => expect(gates.length).toBe(3))
      gates[2]!.resolve(ctxOf(7, 'Alpha'))
      await second
      expect(store.currentEntry?.state).toBe('ready')
      expect(store.currentContext?.name).toBe('Alpha')
    })

    it('未绑定项目(全局页、已 release):无事可做,不发请求', async () => {
      const store = useProjectStore()
      await store.reload()
      expect(gates.length).toBe(0)
      expect(store.currentId).toBeNull()
    })

    it('与 enter 的旧回调互斥:reload 之后才落地的旧拉取零写入', async () => {
      const store = useProjectStore()
      store.enter(7)                       // 在飞(gates[0])
      await vi.waitFor(() => expect(gates.length).toBe(1))
      const reloading = store.reload()     // 作废在飞的这一次
      await vi.waitFor(() => expect(gates.length).toBe(2))
      gates[0]!.resolve(ctxOf(7, '过期'))
      await nextTick()
      await Promise.resolve()
      expect(store.currentEntry?.state).toBe('loading')
      expect(store.currentContext).toBeNull()
      gates[1]!.resolve(ctxOf(7, '最新'))
      await reloading
      expect(store.currentContext?.name).toBe('最新')
    })
  })


describe('project store — 工作选择(改造计划 S05;台账 §3.196)', () => {
  // 「跟随项目默认」('')或用户选定的一个配置引用(ExecConfigPicker 的值);按
  // 用户 + 项目记在本标签页(sessionStorage:刷新可恢复,关标签即失效,重登回到
  // 跟随默认)。只存引用 —— 不存账户、口令、临时调整。授权请求成功前不吐缓存
  // (与 currentContext 同一道闸)。
  beforeEach(() => {
    setActivePinia(createPinia())
    sessionStorage.clear()
    login('alice')
  })

  it('缺省跟随;设了显式配置按项目各记各的,存的只有选择引用', async () => {
    const store = useProjectStore()
    expect(store.workingChoiceOf(7)).toBe('')
    await enterReady(store, 7)
    store.setWorkingChoice(7, '12')
    expect(store.workingChoiceOf(7)).toBe('12')
    expect(store.workingChoiceOf(8)).toBe('')          // 另一个项目互不污染
    // 键按用户名 + 项目:同一个人在别的项目、别的用户在同一个项目都各记各的
    expect(sessionStorage.getItem('chrome.working-selection:v1:alice:7')).toBe('12')
    const raw = JSON.stringify(sessionStorage)
    expect(raw).toContain('12')
    expect(raw).not.toMatch(/password|token|override/)
    store.setWorkingChoice(7, '')
    expect(store.workingChoiceOf(7)).toBe('')
    // 认不出的值一律按跟随(不往存储里写坏值)
    store.setWorkingChoice(7, 'abc')
    expect(store.workingChoiceOf(7)).toBe('')
    expect(JSON.stringify(sessionStorage)).not.toContain('abc')
  })

  it('本标签页内刷新恢复:新 store(同一身份)从 sessionStorage 读回;另一个标签页(清空后)从跟随开始', async () => {
    await enterReady(useProjectStore(), 7)
    useProjectStore().setWorkingChoice(7, '12')
    setActivePinia(createPinia())
    login('alice')
    const reloaded = useProjectStore()
    expect(reloaded.workingChoiceOf(7), '授权前不吐缓存').toBe('')
    await enterReady(reloaded, 7)
    expect(reloaded.workingChoiceOf(7)).toBe('12')
    sessionStorage.clear()                               // 新标签页没有这一份
    setActivePinia(createPinia())
    login('alice')
    const otherTab = useProjectStore()
    await enterReady(otherTab, 7)
    expect(otherTab.workingChoiceOf(7)).toBe('')
  })

  it('存坏了的值(不是配置行 id 串)按跟随读,顺手清掉', async () => {
    sessionStorage.setItem('chrome.working-selection:v1:alice:7', '{"id":12}')
    const store = useProjectStore()
    await enterReady(store, 7)
    expect(store.workingChoiceOf(7)).toBe('')
    expect(sessionStorage.getItem('chrome.working-selection:v1:alice:7')).toBeNull()
  })

  it('按用户隔离:换了账号读不到上一个人的选择;身份变化全清、重登回到跟随默认', async () => {
    const store = useProjectStore()
    await enterReady(store, 7)
    store.setWorkingChoice(7, '12')
    login('bob')
    await nextTick()
    expect(store.workingChoiceOf(7)).toBe('')
    expect(sessionStorage.length, '本标签页的存储一并清掉').toBe(0)
    // 重新进入同一个项目:内存里也不留上一个人的选择
    await enterReady(store, 7)
    expect(store.workingChoiceOf(7), '换了账号后重进同一项目').toBe('')
    store.setWorkingChoice(7, '9')
    login('alice')
    await nextTick()
    expect(sessionStorage.length).toBe(0)
    await enterReady(store, 7)
    expect(store.workingChoiceOf(7), '换回原账号也不留中间那个人的选择').toBe('')
  })

  it('授权校验前不吐缓存:项目 context 没就绪时读不到缓存的选择,就绪后才读得到;项目级失效随之读不到', async () => {
    const store = useProjectStore()
    await enterReady(store, 7)
    store.setWorkingChoice(7, '12')
    expect(store.workingChoiceOf(7)).toBe('12')
    // 重进:loading 期间不吐缓存
    store.leave(7)
    store.enter(7)
    expect(store.entryOf(7)?.state).toBe('loading')
    expect(store.workingChoiceOf(7)).toBe('')
    gates[gates.length - 1]!.resolve(ctxOf(7, 'P'))
    await vi.waitFor(() => expect(store.entryOf(7)?.state).toBe('ready'))
    expect(store.workingChoiceOf(7)).toBe('12')
    // 项目级失效(被移出项目):context 清空,缓存的选择随之读不到
    store.reportFailure(7, apiErr(404, 'not_found'), 'project')
    expect(store.workingChoiceOf(7)).toBe('')
  })

  it('存储不可用(隐私模式 / 配额):只是失去刷新后的延续,不抛、不影响主流程', async () => {
    const spy = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('QuotaExceeded')
    })
    try {
      const store = useProjectStore()
      await enterReady(store, 7)
      expect(() => store.setWorkingChoice(7, '12')).not.toThrow()
      expect(store.workingChoiceOf(7), '内存里的照常').toBe('12')
    } finally {
      spy.mockRestore()
    }
  })
})

describe('project store — ensureReady(改造计划 S06:项目外的宿主读工作选择前先过授权闸)', () => {
  // 编排页 / 方案工作台 / 执行器在项目路由之外,读工作选择前把场景所属项目的授权请求
  // 发出去:条目就绪 workingChoiceOf 才读得到。不动 currentId / layoutBound / resuming、
  // 不写 LAST_PROJECT_KEY —— 侧栏的项目视角不跟着变。
  // gates 是整份文件共用的(gates.length 只增不减):一律记动作前的长度再按下标取。
  beforeEach(() => {
    setActivePinia(createPinia())
    sessionStorage.clear()
    login('alice')
    sessionStorage.setItem('chrome.working-selection:v1:alice:7', '12')
  })

  it('没绑过的项目:发一次 context 请求,落地后工作选择读得到;侧栏的项目视角不动', async () => {
    const store = useProjectStore()
    expect(store.workingChoiceOf(7)).toBe('')          // 授权前不吐缓存
    const n = gates.length
    store.ensureReady(7)
    expect(gates.length).toBe(n + 1)
    expect(store.entryOf(7)?.state).toBe('loading')
    expect(store.workingChoiceOf(7), '在途也不吐').toBe('')
    gates[n]!.resolve(ctxOf(7, 'P'))
    await vi.waitFor(() => expect(store.entryOf(7)?.state).toBe('ready'))
    expect(store.workingChoiceOf(7)).toBe('12')
    // 没有改变「当前项目」:currentId 仍空、不绑 Layout、不在恢复中、没写最近项目
    expect(store.currentId).toBeNull()
    expect(store.layoutBound).toBe(false)
    expect(store.resuming).toBeNull()
    expect(sessionStorage.getItem('chrome.last-project:v1')).toBeNull()
    expect(store.currentContext).toBeNull()            // 壳层照旧没有项目
  })

  it('已就绪的条目不重取;失败态(网络 / 5xx)再调 = 重试', async () => {
    const store = useProjectStore()
    let n = gates.length
    store.ensureReady(7)
    expect(gates.length).toBe(n + 1)
    gates[n]!.reject(new Error('网关超时'))
    await vi.waitFor(() => expect(store.entryOf(7)?.state).toBe('error'))
    expect(store.entryOf(7)?.errorKind).toBeNull()      // 不是项目级失效
    n = gates.length
    store.ensureReady(7)
    expect(gates.length).toBe(n + 1)
    gates[n]!.resolve(ctxOf(7, 'P'))
    await vi.waitFor(() => expect(store.entryOf(7)?.state).toBe('ready'))
    n = gates.length
    store.ensureReady(7)
    expect(gates.length).toBe(n)                       // 就绪后不再发
  })

  it('404 not_found:按项目级失效口径(错误态 kind = project),工作选择读不到', async () => {
    const store = useProjectStore()
    const n = gates.length
    store.ensureReady(7)
    gates[n]!.reject(apiErr(404, 'not_found'))
    await vi.waitFor(() => expect(store.entryOf(7)?.state).toBe('error'))
    expect(store.entryOf(7)?.errorKind).toBe('project')
    expect(store.workingChoiceOf(7)).toBe('')
  })

  it('全局页恢复在途(resuming = 该项目)不插手:恢复在途的标记照常清掉', async () => {
    const store = useProjectStore()
    const n = gates.length
    store.resume(7)                                    // bindWithoutLayout:currentId = 7,resuming = 7
    expect(gates.length).toBe(n + 1)
    expect(store.resuming).toBe(7)
    store.ensureReady(7)
    expect(gates.length, '不另发一次(插手会让 seq 错位,恢复在途的标记清不掉)').toBe(n + 1)
    gates[n]!.resolve(ctxOf(7, 'P'))
    await vi.waitFor(() => expect(store.entryOf(7)?.state).toBe('ready'))
    await vi.waitFor(() => expect(store.resuming).toBeNull())
    expect(store.workingChoiceOf(7)).toBe('12')
  })

  it('Layout 自己的在途(enter 后未落地)不插手;悬挂态(leave 取消在飞)重发、旧回包不落地', async () => {
    const store = useProjectStore()
    const n = gates.length
    store.enter(7)
    expect(store.layoutBound).toBe(true)
    expect(gates.length).toBe(n + 1)
    store.ensureReady(7)
    expect(gates.length).toBe(n + 1)
    // 离开项目路由:取消在飞,条目停在 loading(悬挂)—— 此时没有谁在驱动
    store.leave(7)
    expect(store.entryOf(7)?.state).toBe('loading')
    expect(store.layoutBound).toBe(false)
    store.ensureReady(7)
    expect(gates.length).toBe(n + 2)
    gates[n + 1]!.resolve(ctxOf(7, 'P'))
    await vi.waitFor(() => expect(store.entryOf(7)?.state).toBe('ready'))
    expect(store.workingChoiceOf(7)).toBe('12')
    // leave() 取消的那次晚到:不落地(seq 已变)
    gates[n]!.resolve(ctxOf(99, '旧'))
    await nextTick()
    expect(store.entryOf(7)?.context?.id).toBe(7)
  })

  it('两个项目互不干扰:给 8 发请求不动 7 的条目;工作选择各读各的', async () => {
    const store = useProjectStore()
    sessionStorage.setItem('chrome.working-selection:v1:alice:8', '3')
    const n = gates.length
    store.ensureReady(7)
    store.ensureReady(8)
    expect(gates.length).toBe(n + 2)
    gates[n]!.resolve(ctxOf(7, 'P'))
    gates[n + 1]!.resolve(ctxOf(8, 'Q'))
    await vi.waitFor(() => expect(store.entryOf(7)?.state).toBe('ready'))
    await vi.waitFor(() => expect(store.entryOf(8)?.state).toBe('ready'))
    expect(store.workingChoiceOf(7)).toBe('12')
    expect(store.workingChoiceOf(8)).toBe('3')
  })
})
