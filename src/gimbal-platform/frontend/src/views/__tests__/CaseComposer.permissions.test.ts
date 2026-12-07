/**
 * CaseComposer — 两态可编辑位(DP-08 一期):
 * - 已有对象:详情回包的行级能力位 edit 决定可否保存;所有保存入口最终由
 *   saveDraft 兜底(手动 / 切步骤自动保存 / 运行弹窗前冲刷 / 防抖自动保存 /
 *   另存为前的保存 / 另存为方案)。edit=false、run=true 是合法组合:只读成员
 *   运行服务端版本,不发原件写请求;另存为直接拷贝服务端版本。
 * - 新建对象:目标项目的创建权限(?projectId= 深链经 ProjectContext 表达:
 *   kind / status / 写权限);无深链 = 默认私有空间,立即可编辑。
 * - 能力加载失败(getScenario 拒绝)→ 保持只读,不发任何写请求。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import * as confirmModule from '@/utils/confirmAction'
import CaseComposer from '@/views/CaseComposer.vue'
import * as api from '@/api/scenario-composer'
import * as projectsApi from '@/api/projects'
import { useAuthStore } from '@/stores/auth'
import type { ProjectContext } from '@/api/projects'
import type { Scenario, ScenarioCapabilities } from '@/types/scenario-composer'

const AUTOSAVE_MS = 2500

vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn(async () => false),
  promptAction: vi.fn(async () => null),
}))
vi.mock('@/api/executions', () => ({
  listExecutions: vi.fn(() => Promise.resolve({ items: [], total: 0 })),
}))
vi.mock('@/api/auth_sessions', () => ({
  list: vi.fn(() => Promise.resolve([])),  listAll: vi.fn(() => Promise.resolve(vi.fn(() => Promise.resolve([])))),
}))
vi.mock('@/api/constants', () => ({
  list: vi.fn(() => Promise.resolve([])),
  create: vi.fn(),
  patch: vi.fn(),
  remove: vi.fn(),
}))

/** 行级能力位夹具(与后端 tests/test_row_caps.py EXPECTED 同表) */
const CAPS = {
  readonlyRun: {
    edit: false, schemes: true, run: true, export: true, exportByScheme: true,
    copy: true, copyInProject: false, share: false, promote: false, publish: false,
    unpublish: false, transfer: false, delete: false,
  },
  owner: {
    edit: true, schemes: true, run: true, export: true, exportByScheme: true,
    copy: true, copyInProject: false, share: true, promote: true, publish: true,
    unpublish: false, transfer: false, delete: true,
  },
  /** 公共副本维护者:产品上只读且公共不可执行 */
  publicMaintainer: {
    edit: false, schemes: false, run: false, export: true, exportByScheme: false,
    copy: true, copyInProject: false, share: false, promote: false, publish: false,
    unpublish: true, transfer: true, delete: false,
  },
} satisfies Record<string, ScenarioCapabilities>

function sampleScenario(caps: ScenarioCapabilities, projectId = 7): Scenario {
  return {
    meta: {
      scenarioId: 'sc-demo', name: '订单创建 e2e', description: '', module: '订单',
      priority: 1, author: 'qa', owner: 'qa', tags: [], system: ['fin'],
      version: 'v0.1.0', createTime: '2026-01-01T00:00:00Z',
    },
    steps: [{ call: { service: 'fin-service', method: 'POST', path: '/x' } }] as Scenario['steps'],
    orchestration: { steps: [], resourceMeta: {} },
    dataSetCount: 0, stepCount: 1, tags: [], projectId,
    capabilities: caps, hasPublicCopy: false,
  }
}
function saved(s: Scenario) {
  return { scenario: s, identityWarnings: [] as string[], baseWarnings: [],
    serviceWarnings: { unregistered: [], declaredUrls: [] } }
}
function ctxOf(over: Partial<ProjectContext>): ProjectContext {
  return {
    id: 5, uid: 'pc-5', kind: 'normal', name: '协作项目', isDefault: false,
    status: 'active', effectivePermissions: { 'content.create': true, 'content.write': true },
    capabilities: {}, configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    ...over,
  }
}

let router: Router
async function mountPage(path = '/composer/sc-demo') {
  const pinia = createPinia()
  setActivePinia(pinia)
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/composer/:scenarioId', component: CaseComposer },
      { path: '/scenarios', component: { template: '<div id="scen-list" />' } },
    ],
  })
  router.push(path)
  await router.isReady()
  const w = mount({ template: '<router-view />' }, {
    global: { plugins: [router, pinia] },
    attachTo: document.body,
  })
  await flushPromises()
  return w
}
const btnByText = (w: Awaited<ReturnType<typeof mountPage>>, text: string) =>
  w.findAll('button').find((b) => b.text().includes(text))

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(api, 'listDataSets').mockResolvedValue([])
  vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({} as never)
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
})
afterEach(() => {
  vi.useRealTimers()
  document.body.innerHTML = ''
})

describe('CaseComposer · 已有对象:能力位 edit 驱动(直达)', () => {
  it('edit=false、run=true:只读;手动 / 防抖 / 切步骤 / 开运行弹窗均不发原件写请求,运行仍可发起', async () => {
    vi.spyOn(api, 'getScenario').mockResolvedValue(sampleScenario(CAPS.readonlyRun))
    const update = vi.fn().mockResolvedValue(saved(sampleScenario(CAPS.readonlyRun)))
    vi.spyOn(api, 'updateScenario').mockImplementation(update)
    const w = await mountPage()

    expect(w.find('[data-testid="composer-readonly"]').text()).toContain('只读 · 可运行')
    expect(btnByText(w, '保存草稿')).toBeUndefined()
    expect(btnByText(w, '另存为')).toBeTruthy()          // copy=true → 可另存为副本
    // 整页禁用(授权体系切片 2c,方案 §5.6):此前只挂一枚标签、输入照常可改,
    // 保存时才拦;现在编辑区整块 inert,标签如实说还能做什么
    expect(w.find('.body-split').attributes('inert')).toBeDefined()
    expect(w.find('.body-split').classes()).toContain('is-readonly')
    expect(w.find('[data-testid="composer-readonly"]').attributes('title'))
      .toBe('当前权限不可编辑此场景,编辑区已整体禁用(可运行服务端版本、可另存为副本)')
    // 顶栏「复制」「删除」读位(动线稿 B8:此前无门控):copy=true / delete=false
    expect(w.find('[data-testid="composer-duplicate"]').exists()).toBe(true)
    expect(w.find('[data-testid="composer-delete"]').exists()).toBe(false)

    // 本地改动(过期开关)→ 防抖窗口过后不落库(jsdom 不执行 inert,事件照发;
    // 真实浏览器里这一下点到编辑区就被挡住了,这里钉的是第二道:保存入口的兜底)
    await w.find('button[role="switch"]').trigger('click')
    await flushPromises()
    await vi.advanceTimersByTimeAsync(AUTOSAVE_MS * 2)
    await flushPromises()
    expect(update).not.toHaveBeenCalled()

    // 切步骤(下一步):不触发步进自动保存
    const next = btnByText(w, '下一步')
    expect(next).toBeTruthy()
    await next!.trigger('click')
    await flushPromises()
    expect(update).not.toHaveBeenCalled()

    // 打开运行弹窗:不冲刷原件,弹窗照开(运行服务端版本)
    await w.find('header .primary-btn').trigger('click')
    await flushPromises()
    expect(update).not.toHaveBeenCalled()
    expect(w.findComponent({ name: 'RunDialog' }).exists()).toBe(true)
    w.unmount()
  })

  it('行上没有能力位(旧后端):只读、运行入口置灰 —— 不再按「项目用户」旧投影回落', async () => {
    // 此前缺位 → 可编辑(除非在 /auth/me 的项目快照里是只读成员才回落只读),
    // 运行入口缺位放行。授权体系切片 2c 起一律按位
    const bare: Scenario = sampleScenario(CAPS.owner)
    bare.capabilities = null
    vi.spyOn(api, 'getScenario').mockResolvedValue(bare)
    const update = vi.fn()
    vi.spyOn(api, 'updateScenario').mockImplementation(update)
    const w = await mountPage()

    expect(w.find('[data-testid="composer-readonly"]').text()).toBe('只读')
    expect(btnByText(w, '保存草稿')).toBeUndefined()
    expect(btnByText(w, '另存为')).toBeUndefined()               // copy 缺位 = 不可
    expect(w.find('[data-testid="composer-duplicate"]').exists()).toBe(false)   // 同上
    expect(w.find('[data-testid="composer-delete"]').exists()).toBe(false)     // delete 缺位
    expect(w.find('.body-split').attributes('inert')).toBeDefined()
    expect(w.find('[data-testid="composer-readonly"]').attributes('title'))
      .toBe('当前权限不可编辑此场景,编辑区已整体禁用')
    expect((w.find('header .primary-btn').element as HTMLButtonElement).disabled).toBe(true)
    expect(update).not.toHaveBeenCalled()
    w.unmount()
  })

  it('只读另存为:直接拷贝服务端版本(不先保存原件);目标随源项目类型', async () => {
    vi.spyOn(api, 'getScenario').mockResolvedValue(sampleScenario(CAPS.readonlyRun))
    const update = vi.fn()
    vi.spyOn(api, 'updateScenario').mockImplementation(update)
    vi.mocked(confirmModule.promptAction).mockResolvedValue('只读副本')
    const copy = vi.fn().mockImplementation(async (_p, _id, body) => ({
      ...sampleScenario(CAPS.owner), meta: { ...sampleScenario(CAPS.owner).meta,
        scenarioId: 'sc-copy', name: body.name } }))
    vi.spyOn(api, 'copyProjectScenario').mockImplementation(copy)
    vi.spyOn(projectsApi, 'getDefaultPrivateSpaceId').mockResolvedValue(55)
    const auth = useAuthStore()
    auth.currentUser = { id: 1 } as never

    // 源在私有空间(不在 auth.projects 的协作 / 公共列表里)→ 创建副本 = 同一空间
    const w = await mountPage()
    await btnByText(w, '另存为')!.trigger('click')
    await flushPromises()
    expect(update).not.toHaveBeenCalled()
    expect(copy).toHaveBeenCalledTimes(1)
    expect(copy.mock.calls[0][0]).toBe(7)
    expect(copy.mock.calls[0][2]).toMatchObject({ targetProjectId: 7, name: '只读副本' })
    w.unmount()

    // 源在协作项目 → 复制到我的默认私有空间(mountPage 每次新建 pinia,取新实例)
    document.body.innerHTML = ''
    const w2 = await mountPage()
    const auth2 = useAuthStore()
    auth2.currentUser = { id: 1 } as never
    auth2.projects = [{ id: 7, name: '协作项目', kind: 'normal', role: 'member' }]
    await btnByText(w2, '另存为')!.trigger('click')
    await flushPromises()
    expect(update).not.toHaveBeenCalled()
    expect(copy).toHaveBeenCalledTimes(2)
    expect(copy.mock.calls[1][2]).toMatchObject({ targetProjectId: 55 })
    w2.unmount()
  })

  it('edit=true:能力位路径下保存照常;run=false 时运行入口收起', async () => {
    vi.spyOn(api, 'getScenario').mockResolvedValue(sampleScenario(CAPS.owner))
    const update = vi.fn().mockResolvedValue(saved(sampleScenario(CAPS.owner)))
    vi.spyOn(api, 'updateScenario').mockImplementation(update)
    const w = await mountPage()
    expect(w.find('[data-testid="composer-readonly"]').exists()).toBe(false)
    expect(btnByText(w, '保存草稿')).toBeTruthy()
    // 可编辑:编辑区不 inert;复制 / 删除两位都为真,入口都在
    expect(w.find('.body-split').attributes('inert')).toBeUndefined()
    expect(w.find('[data-testid="composer-duplicate"]').exists()).toBe(true)
    expect(w.find('[data-testid="composer-delete"]').exists()).toBe(true)
    await w.find('button[role="switch"]').trigger('click')
    await vi.advanceTimersByTimeAsync(AUTOSAVE_MS)
    await flushPromises()
    expect(update).toHaveBeenCalledTimes(1)
    w.unmount()

    document.body.innerHTML = ''
    vi.spyOn(api, 'getScenario').mockResolvedValue(sampleScenario(CAPS.publicMaintainer, 1))
    const w2 = await mountPage()
    expect(w2.find('[data-testid="composer-readonly"]').text()).toContain('只读')
    // 运行按钮:canRun=false → 禁用
    expect((w2.find('header .primary-btn').element as HTMLButtonElement).disabled).toBe(true)
    w2.unmount()
  })

  it('能力加载失败(getScenario 拒绝):保持只读,不发任何写请求', async () => {
    vi.spyOn(api, 'getScenario').mockRejectedValue(new Error('boom'))
    const update = vi.fn()
    vi.spyOn(api, 'updateScenario').mockImplementation(update)
    const w = await mountPage()
    expect(w.find('[data-testid="composer-readonly"]').text()).toContain('场景加载失败')
    expect(btnByText(w, '保存草稿')).toBeUndefined()
    await vi.advanceTimersByTimeAsync(AUTOSAVE_MS * 2)
    await flushPromises()
    expect(update).not.toHaveBeenCalled()
    w.unmount()
  })
})

describe('CaseComposer · 新建对象:目标项目的创建权限', () => {
  function ctxMocks(ctx: ProjectContext | null) {
    vi.spyOn(projectsApi, 'getProjectContext')
      .mockImplementation(async () => { if (!ctx) throw new Error('boom'); return ctx })
  }

  it('公共项目 / 归档项目 / 无写权限:只读,不给保存入口', async () => {
    const cases: ProjectContext[] = [
      ctxOf({ kind: 'public', effectivePermissions: {} }),
      ctxOf({ status: 'archived' }),
      ctxOf({ effectivePermissions: {} }),
    ]
    for (const ctx of cases) {
      ctxMocks(ctx)
      const create = vi.fn()
      vi.spyOn(api, 'createProjectScenario').mockImplementation(create)
      const w = await mountPage('/composer/new?projectId=5')
      expect(w.find('[data-testid="composer-readonly"]').text())
        .toContain('只读 · 目标项目不可新建场景')
      expect(btnByText(w, '保存草稿')).toBeUndefined()
      expect(create).not.toHaveBeenCalled()
      w.unmount()
      vi.restoreAllMocks()
    }
  })

  it('协作项目可写成员:可编辑,首存走项目路径创建', async () => {
    ctxMocks(ctxOf({}))
    const create = vi.fn().mockResolvedValue(saved(sampleScenario(CAPS.owner, 5)))
    vi.spyOn(api, 'createProjectScenario').mockImplementation(create)
    const w = await mountPage('/composer/new?projectId=5')
    expect(w.find('[data-testid="composer-readonly"]').exists()).toBe(false)
    expect(btnByText(w, '保存草稿')).toBeTruthy()
    await w.find('input[placeholder="订单创建 e2e"]').setValue('项目内新场景')
    await flushPromises()
    await btnByText(w, '保存草稿')!.trigger('click')
    await flushPromises()
    expect(create).toHaveBeenCalledTimes(1)
    expect(create.mock.calls[0][0]).toBe(5)
    w.unmount()
  })

  it('额外私有空间(属主)/ 无深链:立即可编辑;上下文加载失败 → 只读', async () => {
    // 额外私有空间属主:content.write true → 可编辑
    ctxMocks(ctxOf({ kind: 'private', isDefault: false }))
    const w = await mountPage('/composer/new?projectId=9')
    expect(w.find('[data-testid="composer-readonly"]').exists()).toBe(false)
    w.unmount()
    vi.restoreAllMocks()
    vi.spyOn(api, 'listDataSets').mockResolvedValue([])

    // 无深链 = 默认私有空间:不等探测,立即可编辑
    const probe = vi.spyOn(projectsApi, 'getProjectContext')
    const w2 = await mountPage('/composer/new')
    expect(w2.find('[data-testid="composer-readonly"]').exists()).toBe(false)
    expect(probe).not.toHaveBeenCalled()
    w2.unmount()

    // 深链目标上下文加载失败 → 保持只读(不抢跑首存)
    ctxMocks(null)
    const create = vi.fn()
    vi.spyOn(api, 'createProjectScenario').mockImplementation(create)
    const w3 = await mountPage('/composer/new?projectId=5')
    expect(w3.find('[data-testid="composer-readonly"]').text())
      .toContain('只读 · 目标项目不可新建场景')
    expect(create).not.toHaveBeenCalled()
    w3.unmount()
  })
})
