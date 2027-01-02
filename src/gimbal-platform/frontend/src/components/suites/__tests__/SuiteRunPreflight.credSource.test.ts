/**
 * SuiteRunPreflight — S8 收口:suite 运行的凭证来源选择。
 * suite 属我所在的普通项目(projectId 传入)→ 弹窗出「凭证来源」
 * 选择;换来源按新池重新预检(validate 带 credentialSource);
 * 开始运行回传所选来源。无项目上下文 → 不显示、不带参数。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { DOMWrapper, mount, flushPromises } from '@vue/test-utils'
import SuiteRunPreflight from '@/components/suites/SuiteRunPreflight.vue'
import * as suitesApi from '@/api/suites'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

const OUT = {
  ok: true, unitCount: 2, estimatedRuns: 2, runCap: 200, gates: 0,
  items: [], degraded: false,
  // P1-07(复评):聚合与编排统一口径 —— 预检回包必须带 launch 凭据
  // 才可发起(回包无 launch = 旧后端,新版前端禁用发起)
  launch: { inputCredential: 'A.sig', suiteRev: 1 },
}

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(suitesApi, 'validateSuite').mockResolvedValue(OUT as never)
})

/** shadcn Dialog 渲染在 body(Teleport)—— 从 body 里查 */
function q(sel: string): DOMWrapper<Element> {
  const el = document.body.querySelector(sel)
  if (!el) throw new Error(`body 里找不到 ${sel}`)
  return new DOMWrapper(el)
}

// watch(open) 不带 immediate —— 挂载后再开窗,模拟宿主置位
async function mountDlg(props: Record<string, unknown> = {}) {
  const w = mount(SuiteRunPreflight, {
    props: { open: false, suiteId: 7, ...props },
    global: { stubs: { QTip: true } },
  })
  await w.setProps({ open: true })
  await flushPromises()
  return w
}

describe('S8 收口 · suite 预检凭证来源', () => {
  it('项目上下文:选择可见,切换按新池重新预检,运行回传来源', async () => {
    const w = await mountDlg({ projectId: 5 })
    expect(suitesApi.validateSuite).toHaveBeenCalledWith(7, undefined, undefined, undefined, undefined)
    const sel = q('[data-testid="pf-cred-source"]')
    await sel.setValue('project')
    await flushPromises()
    expect(suitesApi.validateSuite).toHaveBeenCalledWith(7, 'project', undefined, undefined, undefined)
    await q('[data-testid="suite-preflight-run"]').trigger('click')
    // 事件自 5-4 起带第二个参数:这次的逐单元临时调整(没做 = 空表)
    expect(w.emitted('run')?.[0]).toEqual(['project', {}, undefined, OUT.launch])
    w.unmount()
  })

  it('无项目上下文:不显示选择、validate 不带来源、运行回传 personal', async () => {
    const w = await mountDlg()
    expect(document.body.querySelector('[data-testid="pf-cred-source"]')).toBeNull()
    expect(suitesApi.validateSuite).toHaveBeenCalledWith(7, undefined, undefined, undefined, undefined)
    await q('[data-testid="suite-preflight-run"]').trigger('click')
    expect(w.emitted('run')?.[0]).toEqual(['personal', {}, undefined, OUT.launch])
    w.unmount()
  })
})

describe('评审 P1-01 · suite 预检的执行配置贯通', () => {
  async function readyStore(choice?: string) {
    // 上一个用例写进 sessionStorage 的工作选择会串台:先清
    for (const k of Object.keys(sessionStorage)) {
      if (k.startsWith('chrome.working-selection:v1:')) sessionStorage.removeItem(k)
    }
    const { createPinia, setActivePinia } = await import('pinia')
    setActivePinia(createPinia())
    const { useAuthStore } = await import('@/stores/auth')
    useAuthStore().setMe({
      user: { id: 1, username: 'pf_exec', display_name: 'pf_exec',
              role: 'user', is_active: true } as never,
      capabilities: [],
    })
    const projectsApi = await import('@/api/projects')
    vi.spyOn(projectsApi, 'getProjectContext').mockResolvedValue({
      id: 5, uid: 'pc-5', kind: 'normal', name: '我的项目', isDefault: false,
      status: 'active', capabilities: {}, effectivePermissions: {},
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    } as never)
    const { useProjectStore } = await import('@/stores/project')
    const store = useProjectStore()
    await store.ensureReadyAsync(5)
    if (choice) store.setWorkingChoice(5, choice)
    return store
  }

  it('项目上下文:初值 = 工作选择,validate 带显式行;运行事件回传同一个 id', async () => {
    await readyStore('9')
    const w = await mountDlg({ projectId: 5 })
    // validate 带 store 里的工作选择(显式行 9)
    expect(suitesApi.validateSuite).toHaveBeenCalledWith(
      7, undefined, undefined, undefined, 9)
    // 开始运行:事件第三个参数 = 显式行 9
    await q('[data-testid="suite-preflight-run"]').trigger('click')
    expect(w.emitted('run')?.[0]).toEqual(['personal', {}, 9, OUT.launch])
    w.unmount()
  })

  it('工作选择是跟随:validate 不带显式行、运行事件不带 id', async () => {
    await readyStore()
    const w = await mountDlg({ projectId: 5 })
    expect(suitesApi.validateSuite).toHaveBeenCalledWith(
      7, undefined, undefined, undefined, undefined)
    await q('[data-testid="suite-preflight-run"]').trigger('click')
    expect(w.emitted('run')?.[0]).toEqual(['personal', {}, undefined, OUT.launch])
    w.unmount()
  })

  it('首次加载(条目未就绪):就绪后同步工作选择并按它重检(复评 P1-01)', async () => {
    // 修前缺陷的复现场:mount 时项目条目还没就绪(授权请求在飞),
    // workingChoiceOf 读不到缓存 → 拿空值;加载完成后也不再同步 ——
    // 已保存的工作选择(9)静默丢失。既有用例提前 ensureReadyAsync
    // 恰好绕过。这里故意不在开窗前等就绪。
    for (const k of Object.keys(sessionStorage)) {
      if (k.startsWith('chrome.working-selection:v1:')) sessionStorage.removeItem(k)
    }
    sessionStorage.setItem('chrome.working-selection:v1:pf_exec:5', '9')
    const { createPinia, setActivePinia } = await import('pinia')
    setActivePinia(createPinia())
    const { useAuthStore } = await import('@/stores/auth')
    useAuthStore().setMe({
      user: { id: 1, username: 'pf_exec', display_name: 'pf_exec',
              role: 'user', is_active: true } as never,
      capabilities: [],
    })
    // getProjectContext 挂起一个微任务:开窗瞬间条目仍在 loading
    let resolveCtx!: (v: unknown) => void
    const projectsApi = await import('@/api/projects')
    vi.spyOn(projectsApi, 'getProjectContext').mockImplementation(
      () => new Promise((r) => { resolveCtx = r as (v: unknown) => void }))
    const { useProjectStore } = await import('@/stores/project')
    const store = useProjectStore()
    // 不调用 ensureReadyAsync —— 开窗触发弹窗自己的同步逻辑
    void store

    const w = await mountDlg({ projectId: 5 })
    await flushPromises()
    // 授权请求此刻还在飞:validate 第一发不带显式行(拿不到缓存)
    expect(suitesApi.validateSuite).toHaveBeenCalledWith(
      7, undefined, undefined, undefined, undefined)
    // 请求落地 → 条目就绪
    resolveCtx({
      id: 5, uid: 'pc-5', kind: 'normal', name: '我的项目', isDefault: false,
      status: 'active', capabilities: {}, effectivePermissions: {},
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    })
    await flushPromises()
    await flushPromises()
    // 就绪后:按工作选择(9)重检
    expect(suitesApi.validateSuite).toHaveBeenCalledWith(
      7, undefined, undefined, undefined, 9)
    await q('[data-testid="suite-preflight-run"]').trigger('click')
    expect(w.emitted('run')?.[0]).toEqual(['personal', {}, 9, OUT.launch])
    w.unmount()
  })

  it('等待期间的提交窗口:同步未完成前发起键不可点(第三轮 P1-02)', async () => {
    // 复评实测:上下文未返回时第一发预检按「跟随」过了,发起键可点、
    // 事件带 undefined;上下文随后才恢复 9 —— 错的配置已经发起。
    // 修:execSynced = false 期间 canRun 恒假。
    for (const k of Object.keys(sessionStorage)) {
      if (k.startsWith('chrome.working-selection:v1:')) sessionStorage.removeItem(k)
    }
    sessionStorage.setItem('chrome.working-selection:v1:pf_exec:5', '9')
    const { createPinia, setActivePinia } = await import('pinia')
    setActivePinia(createPinia())
    const { useAuthStore } = await import('@/stores/auth')
    useAuthStore().setMe({
      user: { id: 1, username: 'pf_exec', display_name: 'pf_exec',
              role: 'user', is_active: true } as never,
      capabilities: [],
    })
    let resolveCtx!: (v: unknown) => void
    const projectsApi = await import('@/api/projects')
    vi.spyOn(projectsApi, 'getProjectContext').mockImplementation(
      () => new Promise((r) => { resolveCtx = r as (v: unknown) => void }))
    const { useProjectStore } = await import('@/stores/project')
    void useProjectStore()

    const w = await mountDlg({ projectId: 5 })
    await flushPromises()
    // 第一发预检已按「跟随」回来(OUT 恒 ok):预检是绿的,但同步未完成
    const btn = q('[data-testid="suite-preflight-run"]')
    expect((btn.element as HTMLButtonElement).disabled).toBe(true)
    btn.trigger('click')
    await flushPromises()
    expect(w.emitted('run')).toBeUndefined()
    // 上下文落地 → 同步完成、按 9 重检 → 此时才可发起
    resolveCtx({
      id: 5, uid: 'pc-5', kind: 'normal', name: '我的项目', isDefault: false,
      status: 'active', capabilities: {}, effectivePermissions: {},
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    })
    await flushPromises()
    await flushPromises()
    const btn2 = q('[data-testid="suite-preflight-run"]')
    expect((btn2.element as HTMLButtonElement).disabled).toBe(false)
    await btn2.trigger('click')
    expect(w.emitted('run')?.[0]).toEqual(['personal', {}, 9, OUT.launch])
    w.unmount()
  })

  it('在途加载由别人驱动:ensureReadyAsync 立即返回也不放行(第四轮 P1-01)', async () => {
    for (const k of Object.keys(sessionStorage)) {
      if (k.startsWith('chrome.working-selection:v1:')) sessionStorage.removeItem(k)
    }
    sessionStorage.setItem('chrome.working-selection:v1:pf_exec:5', '9')
    const { createPinia, setActivePinia } = await import('pinia')
    setActivePinia(createPinia())
    const { useAuthStore } = await import('@/stores/auth')
    useAuthStore().setMe({
      user: { id: 1, username: 'pf_exec', display_name: 'pf_exec',
              role: 'user', is_active: true } as never,
      capabilities: [],
    })
    // 全局页正在恢复这个项目(条目 loading,由 resuming 驱动)——
    // 弹窗的 ensureReadyAsync 对这种在途立即返回
    let resolveCtx!: (v: unknown) => void
    const projectsApi = await import('@/api/projects')
    vi.spyOn(projectsApi, 'getProjectContext').mockImplementation(
      () => new Promise((r) => { resolveCtx = r as (v: unknown) => void }))
    const { useProjectStore } = await import('@/stores/project')
    const store = useProjectStore()
    void store.resume(5)     // 别人驱动的在途加载(不 await)

    const w = await mountDlg({ projectId: 5 })
    await flushPromises()
    // 预检绿了,但条目仍 loading → 同步没完成 → 不可发起
    const btn = q('[data-testid="suite-preflight-run"]')
    expect((btn.element as HTMLButtonElement).disabled).toBe(true)
    btn.trigger('click')
    await flushPromises()
    expect(w.emitted('run')).toBeUndefined()
    // 在途落地 → 状态 watch 收口 → 按 9 重检 → 可发起
    resolveCtx({
      id: 5, uid: 'pc-5', kind: 'normal', name: '我的项目', isDefault: false,
      status: 'active', capabilities: {}, effectivePermissions: {},
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    })
    await flushPromises()
    await flushPromises()
    const btn2 = q('[data-testid="suite-preflight-run"]')
    expect((btn2.element as HTMLButtonElement).disabled).toBe(false)
    await btn2.trigger('click')
    expect(w.emitted('run')?.[0]).toEqual(['personal', {}, 9, OUT.launch])
    w.unmount()
  })

  it('关闭重开 / 跨项目:旧项目的晚到回包不得改新弹窗的选择(第四轮 P1-02)', async () => {
    for (const k of Object.keys(sessionStorage)) {
      if (k.startsWith('chrome.working-selection:v1:')) sessionStorage.removeItem(k)
    }
    sessionStorage.setItem('chrome.working-selection:v1:pf_exec:6', '4') // B 的选择
    const { createPinia, setActivePinia } = await import('pinia')
    setActivePinia(createPinia())
    const { useAuthStore } = await import('@/stores/auth')
    useAuthStore().setMe({
      user: { id: 1, username: 'pf_exec', display_name: 'pf_exec',
              role: 'user', is_active: true } as never,
      capabilities: [],
    })
    const projectsApi = await import('@/api/projects')
    const pending = new Map<number, (v: unknown) => void>()
    vi.spyOn(projectsApi, 'getProjectContext').mockImplementation(
      (id: number) => new Promise((r) => { pending.set(id, r as (v: unknown) => void) }))
    const { useProjectStore } = await import('@/stores/project')
    void useProjectStore()

    // A(项目 5)的请求挂起 → 关窗 → 换 B(项目 6)
    const w = await mountDlg({ projectId: 5 })
    await flushPromises()
    await w.setProps({ open: false })
    await flushPromises()
    await w.setProps({ open: true, projectId: 6 })
    await flushPromises()
    // A 的条目请求落地(晚到):不得改 B 弹窗的选择、不得触发 B 的重检
    pending.get(5)?.({
      id: 5, uid: 'pc-5', kind: 'normal', name: 'A', isDefault: false,
      status: 'active', capabilities: {}, effectivePermissions: {},
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    })
    await flushPromises()
    await flushPromises()
    // B 的条目仍 loading → 不可发起(未被 A 的回包解锁)
    const btn = q('[data-testid="suite-preflight-run"]')
    expect((btn.element as HTMLButtonElement).disabled).toBe(true)
    btn.trigger('click')
    await flushPromises()
    expect(w.emitted('run')).toBeUndefined()
    // B 的请求落地 → 按 B 的选择(4)发起
    pending.get(6)?.({
      id: 6, uid: 'pc-6', kind: 'normal', name: 'B', isDefault: false,
      status: 'active', capabilities: {}, effectivePermissions: {},
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    })
    await flushPromises()
    await flushPromises()
    const btn2 = q('[data-testid="suite-preflight-run"]')
    expect((btn2.element as HTMLButtonElement).disabled).toBe(false)
    await btn2.trigger('click')
    expect(w.emitted('run')?.[0]).toEqual(['personal', {}, 4, OUT.launch])
    w.unmount()
  })

  /** 私有空间也贯通工作选择(第五轮 P1-01 的核心场景):管理/编排页
   *  传 execProjectId = 真实归属(私有空间),凭证资格 projectId = null ——
   *  修前一个 projectId 两用,私有空间被滤成 null,选择器跟着消失。 */
  it('私有空间:凭证选择不出、执行配置按归属项目的工作选择发起(第五轮 P1-01)', async () => {
    for (const k of Object.keys(sessionStorage)) {
      if (k.startsWith('chrome.working-selection:v1:')) sessionStorage.removeItem(k)
    }
    sessionStorage.setItem('chrome.working-selection:v1:pf_exec:5', '9')
    const { createPinia, setActivePinia } = await import('pinia')
    setActivePinia(createPinia())
    const { useAuthStore } = await import('@/stores/auth')
    useAuthStore().setMe({
      user: { id: 1, username: 'pf_exec', display_name: 'pf_exec',
              role: 'user', is_active: true } as never,
      capabilities: [],
    })
    const projectsApi = await import('@/api/projects')
    vi.spyOn(projectsApi, 'getProjectContext').mockResolvedValue({
      id: 5, uid: 'pc-5', kind: 'private', name: '我的空间', isDefault: true,
      status: 'active', capabilities: {}, effectivePermissions: {},
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    } as never)
    const { useProjectStore } = await import('@/stores/project')
    void useProjectStore()

    // 凭证资格 null(私有空间);执行配置上下文 = 归属项目 5
    const w = await mountDlg({ projectId: null, execProjectId: 5 })
    await flushPromises()
    await flushPromises()
    // 凭证选择不出;执行配置选择器在
    expect(document.body.querySelector('[data-testid="pf-cred-source"]')).toBeNull()
    expect(document.body.querySelector('[data-testid="pf-exec-config"]')).not.toBeNull()
    await q('[data-testid="suite-preflight-run"]').trigger('click')
    // 与列表入口同一套工作配置:带 9,不是 undefined
    expect(w.emitted('run')?.[0]).toEqual(['personal', {}, 9, OUT.launch])
    w.unmount()
  })

  /** 三入口同配置(第五轮 P1-01 验收):列表(两者同项目)、管理
   *  (execProjectId=归属、projectId=null)、编排(execProjectId=归属、
   *  projectId=null)—— 同一工作选择,事件同一个 id。 */
  it('三入口同一套工作配置 → 同一个执行参数(第五轮 P1-01)', async () => {
    for (const k of Object.keys(sessionStorage)) {
      if (k.startsWith('chrome.working-selection:v1:')) sessionStorage.removeItem(k)
    }
    sessionStorage.setItem('chrome.working-selection:v1:pf_exec:5', '9')
    const { createPinia, setActivePinia } = await import('pinia')
    setActivePinia(createPinia())
    const { useAuthStore } = await import('@/stores/auth')
    useAuthStore().setMe({
      user: { id: 1, username: 'pf_exec', display_name: 'pf_exec',
              role: 'user', is_active: true } as never,
      capabilities: [],
    })
    const projectsApi = await import('@/api/projects')
    vi.spyOn(projectsApi, 'getProjectContext').mockResolvedValue({
      id: 5, uid: 'pc-5', kind: 'normal', name: '项目', isDefault: false,
      status: 'active', capabilities: {}, effectivePermissions: {},
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    } as never)
    const { useProjectStore } = await import('@/stores/project')
    void useProjectStore()

    const entries: Array<Record<string, unknown>> = [
      { projectId: 5 },                    // 列表入口(项目镜头)
      { projectId: null, execProjectId: 5 }, // 管理/编排入口(凭证无资格)
    ]
    for (const props of entries) {
      const w = await mountDlg(props)
      await flushPromises()
      await flushPromises()
      await q('[data-testid="suite-preflight-run"]').trigger('click')
      expect(w.emitted('run')?.[0], `入口 ${JSON.stringify(props)}`)
        .toEqual(['personal', {}, 9, OUT.launch])
      w.unmount()
      document.body.innerHTML = ''
    }
  })

  /** 上下文加载失败(第五轮 P2-01):不静默按「跟随」放行 —— 锁提交、
   *  出横幅;重试成功后按工作选择重检放行。 */
  it('上下文加载失败:锁提交 + 横幅 + 重试后按工作选择发起(第五轮 P2-01)', async () => {
    for (const k of Object.keys(sessionStorage)) {
      if (k.startsWith('chrome.working-selection:v1:')) sessionStorage.removeItem(k)
    }
    sessionStorage.setItem('chrome.working-selection:v1:pf_exec:5', '9')
    const { createPinia, setActivePinia } = await import('pinia')
    setActivePinia(createPinia())
    const { useAuthStore } = await import('@/stores/auth')
    useAuthStore().setMe({
      user: { id: 1, username: 'pf_exec', display_name: 'pf_exec',
              role: 'user', is_active: true } as never,
      capabilities: [],
    })
    let fail = true
    const projectsApi = await import('@/api/projects')
    vi.spyOn(projectsApi, 'getProjectContext').mockImplementation(async () => {
      if (fail) throw new Error('network down')
      return {
        id: 5, uid: 'pc-5', kind: 'normal', name: '项目', isDefault: false,
        status: 'active', capabilities: {}, effectivePermissions: {},
        configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
      } as never
    })
    const { useProjectStore } = await import('@/stores/project')
    void useProjectStore()

    const w = await mountDlg({ projectId: 5 })
    await flushPromises()
    await flushPromises()
    // 失败:横幅在、按钮锁住、点击无效
    expect(document.body.querySelector('[data-testid="pf-ctx-error"]')).not.toBeNull()
    const btn = q('[data-testid="suite-preflight-run"]')
    expect((btn.element as HTMLButtonElement).disabled).toBe(true)
    btn.trigger('click')
    await flushPromises()
    expect(w.emitted('run')).toBeUndefined()
    // 重试:网络恢复 → 按工作选择(9)重检 → 放行
    fail = false
    await q('[data-testid="pf-ctx-retry"]').trigger('click')
    await flushPromises()
    await flushPromises()
    const btn2 = q('[data-testid="suite-preflight-run"]')
    expect((btn2.element as HTMLButtonElement).disabled).toBe(false)
    await btn2.trigger('click')
    expect(w.emitted('run')?.[0]).toEqual(['personal', {}, 9, OUT.launch])
    w.unmount()
  })
})
