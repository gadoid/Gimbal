/** SchemeWorkbench — 离开保护(DP-07 useLeaveGuard)。
 *
 * 方案草稿是本地快照、没有自动保存:原先路由离开 / 同记录换场景 / 关页
 * 刷新都静默丢改动。口径与 useLeaveGuard 单测一致:dirty 拦截,取消留下,
 * 确认 = 保存并离开(updateRunScheme),保存失败留在页面;beforeunload 同拦。
 * 守卫只在 matched 路由记录上下文注册 → 真实 router + <router-view> 挂载
 * (本文件不 mock vue-router)。夹具同 SchemeWorkbench.save.test。 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import * as api from '@/api/scenario-composer'
import SchemeWorkbench from '@/views/SchemeWorkbench.vue'
import * as confirmModule from '@/utils/confirmAction'

vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn(async () => true),
  promptAction: vi.fn(async () => null),
}))
// axios 实例 mock(错误形状走真实 @/api/httpError,见 save.test 同款说明)
vi.mock('@/api/http', () => ({
  default: { get: vi.fn(), put: vi.fn(), post: vi.fn(), delete: vi.fn() },
}))

const SCHEME_DEFAULT = {
  schemeId: 'rs-001', name: '默认方案', isDefault: true, revision: 3,
  dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
  options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
}
const SCHEME_A = {
  schemeId: 'rs-002', name: '冒烟', isDefault: false, revision: 7,
  dataSetSelection: [{ datasetId: 'ds-001', rowIndexes: [0] }],
  injectionEntryIds: [], serviceBindings: {},
  options: { step_from: null, step_to: null, n_runs: 2, parallel: 1, subscribe: null },
}
const DS_0 = { datasetId: 'ds-000', scenarioId: 'sc-wb', name: '基线', rowCount: 2, preview: [] }
const DS_1 = { datasetId: 'ds-001', scenarioId: 'sc-wb', name: '主流程', rowCount: 3, preview: [] }

const GUARD_ARGS = [
  '当前方案有未保存的修改,离开将丢失这些修改。',
  '未保存的修改',
  { type: 'warning', confirmButtonText: '保存并离开', cancelButtonText: '留在本页' },
]

describe('SchemeWorkbench — 离开保护(DP-07 useLeaveGuard)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.spyOn(api, 'listRunSchemes').mockResolvedValue([SCHEME_DEFAULT, SCHEME_A])
    vi.spyOn(api, 'getScenario').mockResolvedValue({
      meta: { scenarioId: 'sc-wb', name: 'WB' }, steps: [], stepCount: 1,
      // 行能力位(授权体系切片 2c 起缺位即只读):夹具请求者可编辑、可运行
      capabilities: { edit: true, run: true },
    } as never)
    vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({
      definition: { steps: [], config: { vars: {}, services: {} } },
      orchestration: { steps: [], resourceMeta: {} },
      assertionRegistry: { entries: [] },
    } as never)
    vi.spyOn(api, 'listDataSets').mockResolvedValue([DS_0, DS_1])
    vi.spyOn(api, 'updateRunScheme').mockResolvedValue(SCHEME_A)
    vi.mocked(confirmModule.confirmAction).mockResolvedValue(true)
  })
  afterEach(() => vi.restoreAllMocks())

  /** 深链 ?scheme=rs-002 选中非默认方案「冒烟」→ 数据区可见(默认方案隐藏数据区,
   *  夹具同 save.test)。 */
  async function mountGuarded(path = '/scenarios/sc-wb/schemes?scheme=rs-002') {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/scenarios/:scenarioId/schemes', component: SchemeWorkbench },
        { path: '/other', component: { template: '<div/>' } },
      ],
    })
    await router.push(path)
    await router.isReady()
    const host = mount({ template: '<router-view />' }, {
      global: { plugins: [router] }, attachTo: document.body,
    })
    await flushPromises()
    return { host, router }
  }

  /** 勾选未选中的数据集 tile = 改动方案草稿 → 脏态。 */
  async function edit(host: ReturnType<typeof mount>) {
    await host.findAll('[data-testid="ds-tile"] input[type="checkbox"]')[0]!.setValue(true)
    await flushPromises()
  }

  it('dirty 离开路由 → 拦截;取消 = 留在页面且不保存', async () => {
    const { host, router } = await mountGuarded()
    await edit(host)

    vi.mocked(confirmModule.confirmAction).mockResolvedValueOnce(false)
    await router.push('/other')
    await flushPromises()
    expect(confirmModule.confirmAction).toHaveBeenCalledWith(...GUARD_ARGS)
    expect(router.currentRoute.value.path).toBe('/scenarios/sc-wb/schemes')
    expect(api.updateRunScheme).not.toHaveBeenCalled()
    host.unmount()
    document.body.innerHTML = ''
  })

  it('确认(保存并离开)→ 先 PUT 方案再离开;保存失败 → 留在页面', async () => {
    const { host, router } = await mountGuarded()
    await edit(host)
    await router.push('/other')
    await flushPromises()
    expect(api.updateRunScheme).toHaveBeenCalledTimes(1)
    expect(router.currentRoute.value.path).toBe('/other')
    host.unmount()
    document.body.innerHTML = ''

    vi.spyOn(api, 'updateRunScheme').mockRejectedValue(new Error('network'))
    const again = await mountGuarded()
    await edit(again.host)
    await again.router.push('/other')
    await flushPromises()
    expect(api.updateRunScheme).toHaveBeenCalledTimes(2)
    expect(again.router.currentRoute.value.path).toBe('/scenarios/sc-wb/schemes')
    again.host.unmount()
    document.body.innerHTML = ''
  })

  it('clean 离开:直接放行,不弹窗', async () => {
    const { host, router } = await mountGuarded()
    await router.push('/other')
    await flushPromises()
    expect(confirmModule.confirmAction).not.toHaveBeenCalled()
    expect(router.currentRoute.value.path).toBe('/other')
    host.unmount()
    document.body.innerHTML = ''
  })

  it('同记录换场景(A→B)同样是离开:拦截;取消留在 A', async () => {
    const { host, router } = await mountGuarded()
    await edit(host)

    vi.mocked(confirmModule.confirmAction).mockResolvedValueOnce(false)
    await router.push('/scenarios/sc-other/schemes?scheme=rs-002')
    await flushPromises()
    expect(confirmModule.confirmAction).toHaveBeenCalledWith(...GUARD_ARGS)
    expect(router.currentRoute.value.path).toBe('/scenarios/sc-wb/schemes')
    host.unmount()
    document.body.innerHTML = ''
  })

  it('beforeunload:dirty 时关页 / 刷新拦截,clean 放行', async () => {
    const { host } = await mountGuarded()
    const fire = () => {
      const ev = new Event('beforeunload', { cancelable: true })
      window.dispatchEvent(ev)
      return ev.defaultPrevented
    }
    expect(fire()).toBe(false)
    await edit(host)
    expect(fire()).toBe(true)
    host.unmount()
    document.body.innerHTML = ''
  })
})
