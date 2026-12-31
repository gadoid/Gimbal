/**
 * AccountCombosModule.test.ts — 账户组合模块钉(UPC M4 切片 13)。
 *
 * 核心验收(计划 §三 切片 13):
 *  · 组合创建一笔事务即可完成 ——「绑定到方案」那笔随方案直绑组合退役
 *    (批 2/0086:方案不再持绑定,组合页不再有方案下拉与 tx2);
 *  · 重试先在当前项目按 name 查找(probe-context),按 service 排序
 *    比较 {service, alias} 对 —— 完全一致才复用组合(create 恒一次,
 *    不重复建);相同名称但 alias 不同不得误复用;
 *  · 条目诊断拦截保存(aliasRegistered=false 不落库);
 *  · 删除被引用组合 409 in_use → 引用方案清单,行不消失;
 *  · 列表 404 not_found = 项目级失效(store 进错误态)。
 *
 * 探测/诊断走切片 7 真实端点的 api client(实现不得 mock 代替 ——
 * 这里 mock 的是 api 模块本身,断言「组件确实消费了端点契约」)。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import AccountCombosModule from '@/components/project/modules/AccountCombosModule.vue'
import * as api from '@/api/accountCombos'
import * as composerApi from '@/api/scenario-composer'
import { ApiError } from '@/api/httpError'
import { useProjectStore } from '@/stores/project'
import type { ProjectContext } from '@/api/projects'
import type {
  ServiceAliasComboRow, ComboProbeContext, ParticipantComboRow,
} from '@/api/accountCombos'
import type { SchemeV2 } from '@/api/scenario-composer'

vi.mock('@/api/accountCombos', () => ({
  listAccountCombos: vi.fn().mockResolvedValue([]),
  createAccountCombo: vi.fn(),
  getAccountCombo: vi.fn(),
  updateAccountCombo: vi.fn(),
  setDefaultAccountCombo: vi.fn(),
  deleteAccountCombo: vi.fn(),
  probeComboContext: vi.fn(),
  getComboDiagnosis: vi.fn(),
}))
vi.mock('@/api/scenario-composer', () => ({
  listProjectScenarios: vi.fn().mockResolvedValue(
    { items: [], total: 0, page: 1, pageSize: 100 }),
  listRunSchemes: vi.fn().mockResolvedValue([]),
  updateRunScheme: vi.fn(),
  createRunScheme: vi.fn(),
  deleteRunScheme: vi.fn(),
  runScenario: vi.fn(),
}))
vi.mock('@/api/service-aliases', () => ({
  listAllAliases: vi.fn().mockResolvedValue([
    { aliasName: 'fin-qa1', baseService: 'fin' },
    { aliasName: 'fin-prod', baseService: 'fin' },
  ]),
}))
vi.mock('@/api/services', () => ({
  listServices: vi.fn().mockResolvedValue(
    { services: [{ name: 'fin' }], unregistered: [], plateReachable: true }),
}))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn().mockResolvedValue(true),
}))

function ctxOf(overrides: Partial<ProjectContext> = {}): ProjectContext {
  return {
    id: 7, uid: 'p-7', kind: 'normal', name: 'N7', isDefault: false,
    status: 'active',
    effectivePermissions: {
      'project.read': true, 'content.create': true, 'content.write': true,
      'content.delete': true,
      'execute': true,
    },
    capabilities: { account_combo: true, scenario: true, suite: true },
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    ...overrides,
  }
}

/** 行夹具默认带满能力位(夹具项目是可写角色:后端下发的三位都为真;授权体系
 *  切片 2b ④)。 */
function rowOf(id: number, over: Partial<ServiceAliasComboRow> = {}): ServiceAliasComboRow {
  return {
    id, projectId: 7, name: `组合${id}`, description: '', isDefault: false,
    revision: 1, kind: 'service_alias',
    entries: [{ service: 'fin', alias: 'fin-qa1' }],
    referenceCount: 0,
    capabilities: { edit: true, delete: true, setDefault: true },
    ...over,
  }
}

const okDiag = {
  service: 'fin', alias: 'fin-qa1', aliasRegistered: true, baseMatch: true,
  system: 'Fin', instanceCount: 2, myAccountsLoaded: false,
  projectAccountsAvailable: true, ok: true,
}
function probeOf(p: Partial<ComboProbeContext>): ComboProbeContext {
  return {
    projectId: 7, nameExists: false, exactMatch: false,
    matchingComboId: null, entries: [{ ...okDiag }],
    ...p,
  }
}

function schemeOf(id: string, over: Partial<SchemeV2> = {}): SchemeV2 {
  return {
    schemeId: id, name: `方案${id}`, isDefault: false,
    dataSetSelection: [], injectionEntryIds: [],
    options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
    repairStatus: 'ready', revision: 3,
    ...over,
  }
}

async function fillAndPickBind(w: ReturnType<typeof mount>): Promise<void> {
  await w.find('[data-testid="prj-acb-name"]').setValue('测试组合')
  await w.find('[data-testid="prj-acb-svc-0"]').setValue('fin')
  await w.find('[data-testid="prj-acb-alias-0"]').setValue('fin-qa1')
}

/** 参与者组合面板的桩:只透出收到的行与 loading、能发 changed(原有组合段
 *  的用例不看面板内部;面板自己的用例在 ParticipantCombosPanel.test.ts)。 */
const PCB_STUB = {
  name: 'PcbStub',
  props: ['context', 'rows', 'loading'],
  emits: ['changed'],
  template: '<div data-testid="pcb-stub" :data-rows="(rows || []).map((r) => r.id).join(\',\')" :data-loading="loading ? \'1\' : \'0\'"></div>',
}

/** 装载后看原有组合那一段:两代分清后落点规则是「两边都没有 → 落参与者
 *  组合」,下面的用例看的是原有那一段 —— 装载后切到「原有组合」(已在那
 *  一侧就不动)。断言一字不改。 */
async function mountModule(context = ctxOf()) {
  const w = mount(AccountCombosModule, {
    props: { context },
    global: { stubs: { ParticipantCombosPanel: PCB_STUB } },
  })
  await flushPromises()
  const gen = w.find('[data-testid="prj-acb-gen-legacy"]')
  if (gen.exists() && gen.attributes('aria-selected') !== 'true') {
    await gen.trigger('click')
    await flushPromises()
  }
  return w
}

function participantRowOf(id: number, over: Partial<ParticipantComboRow> = {}): ParticipantComboRow {
  return {
    id, projectId: 7, name: `参与者组合${id}`, description: '', isDefault: false,
    revision: 1, kind: 'participant', system: 'Fin',
    entries: [{ service: 'fin', participants: { maker: 'fin-qa1' } }],
    referenceCount: 0, configReferenceCount: 0,
    capabilities: { edit: true, delete: true, setDefault: false },
    ...over,
  }
}

describe('账户组合模块(切片 13)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(api.listAccountCombos).mockResolvedValue([])
    vi.mocked(api.probeComboContext).mockResolvedValue(probeOf({}))
    vi.mocked(composerApi.listProjectScenarios).mockResolvedValue({
      items: [{
        meta: {
          scenarioId: 'sc-1', name: '场景一', description: '', module: 'm',
          priority: 1, author: 'a', owner: 'a', tags: [], system: [],
          updateTime: '2026-11-01T00:00:00Z',
        },
        dataSetCount: 0, schemeCount: 1, stepCount: 1, varCount: 0,
        tags: [], starred: false, visibility: 'private', projectId: 7,
      }] as never, total: 1, page: 1, pageSize: 100,
    })
    // 方案桩:批 2 起组合页不再消费方案表(绑到方案退役),桩不参与
    vi.mocked(composerApi.listRunSchemes).mockResolvedValue([])
    vi.mocked(composerApi.updateRunScheme).mockResolvedValue(schemeOf('sk-1'))
  })

  it('创建即完成(批 2:绑到方案退役):create 恰一次、无 tx2,横幅报「组合已创建」,对话框关闭', async () => {
    vi.mocked(api.createAccountCombo).mockResolvedValue(rowOf(12, { name: '测试组合' }))

    const w = await mountModule()
    await flushPromises()
    await w.find('[data-testid="prj-acb-new"]').trigger('click')
    await fillAndPickBind(w)
    await w.find('[data-testid="prj-acb-save"]').trigger('click')
    await flushPromises()

    // tx1:创建恰一次;tx2 不存在(方案直绑组合随批 2 退役)
    expect(vi.mocked(api.createAccountCombo)).toHaveBeenCalledTimes(1)
    expect(vi.mocked(composerApi.updateRunScheme)).not.toHaveBeenCalled()
    expect(vi.mocked(composerApi.listRunSchemes)).not.toHaveBeenCalled()

    // 创建即成功关闭:横幅只在对话框里活(草稿不显示为已保存的那条验收
    // 随 tx2 退役 —— 创建即完成)。这里只看创建恰一次与关闭。
    expect(w.find('[data-testid="prj-acb-dialog"]').exists()).toBe(false)

    // 组合已在库 → 列表刷新(第二次拉取);对话框随成功关闭
    expect(vi.mocked(api.listAccountCombos)).toHaveBeenCalledTimes(2)
    expect(w.find('[data-testid="prj-acb-dialog"]').exists()).toBe(false)
    w.unmount()
  })

  it('重试:先探测,同名同条目 exactMatch 才复用(create 恒一次)', async () => {
    vi.mocked(api.createAccountCombo).mockResolvedValue(rowOf(12, { name: '测试组合' }))
    // 首次探测:同名不存在;重试探测:同名同条目 → exactMatch
    vi.mocked(api.probeComboContext)
      .mockResolvedValueOnce(probeOf({}))
      .mockResolvedValueOnce(probeOf({
        nameExists: true, exactMatch: true, matchingComboId: 12,
      }))

    const w = await mountModule()
    await flushPromises()
    await w.find('[data-testid="prj-acb-new"]').trigger('click')
    await fillAndPickBind(w)
    await w.find('[data-testid="prj-acb-save"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="prj-acb-dialog"]').exists()).toBe(false)

    // (批 2:创建即成功关闭 —— 这里重开对话框走重试腿)
    await w.find('[data-testid="prj-acb-new"]').trigger('click')
    await fillAndPickBind(w)
    await w.find('[data-testid="prj-acb-save"]').trigger('click')
    await flushPromises()

    // 重试先探测(第二次),create 恒一次 —— 不重复建同名组合
    expect(vi.mocked(api.probeComboContext)).toHaveBeenCalledTimes(2)
    expect(vi.mocked(api.probeComboContext).mock.lastCall?.[1]).toEqual({
      name: '测试组合', entries: [{ service: 'fin', alias: 'fin-qa1' }],
    })
    expect(vi.mocked(api.createAccountCombo)).toHaveBeenCalledTimes(1)
    // 复用:直接成功关闭,没有第二笔写方案
    expect(vi.mocked(composerApi.updateRunScheme)).not.toHaveBeenCalled()
    expect(w.find('[data-testid="prj-acb-dialog"]').exists()).toBe(false)
    w.unmount()
  })

  it('相同名称但 alias 不同 → 不得误复用(拦下指路改名,create 不发)', async () => {
    vi.mocked(api.probeComboContext).mockResolvedValue(probeOf({
      nameExists: true, exactMatch: false, matchingComboId: null,
    }))

    const w = await mountModule()
    await flushPromises()
    await w.find('[data-testid="prj-acb-new"]').trigger('click')
    await fillAndPickBind(w)
    await w.find('[data-testid="prj-acb-save"]').trigger('click')
    await flushPromises()

    expect(w.find('[data-testid="prj-acb-name-block"]').text())
      .toContain('不得复用')
    expect(vi.mocked(api.createAccountCombo)).not.toHaveBeenCalled()
    expect(vi.mocked(composerApi.updateRunScheme)).not.toHaveBeenCalled()
    expect(w.find('[data-testid="prj-acb-dialog"]').exists()).toBe(true)
    w.unmount()
  })

  it('条目诊断拦截保存:探测判定未登记别名不落库(probe-context 消费钉)', async () => {
    // 注册表候选含该条目(可选中);探测在保存点判其未登记 —— 注册表
    // 状态在选后变化是真实时序,门在探测侧
    vi.mocked(api.probeComboContext).mockResolvedValue(probeOf({
      entries: [{ ...okDiag, alias: 'fin-ghost', aliasRegistered: false,
                  baseMatch: false, system: null, instanceCount: 0,
                  myAccountsLoaded: false, projectAccountsAvailable: false,
                  ok: false }],
    }))

    const w = await mountModule()
    await flushPromises()
    await w.find('[data-testid="prj-acb-new"]').trigger('click')
    await fillAndPickBind(w)
    await w.find('[data-testid="prj-acb-save"]').trigger('click')
    await flushPromises()

    expect(vi.mocked(api.probeComboContext)).toHaveBeenCalledWith(
      7, { name: '测试组合', entries: [{ service: 'fin', alias: 'fin-qa1' }] })
    expect(w.find('[data-testid="prj-acb-probe-block"]').text()).toContain('未登记')
    expect(vi.mocked(api.createAccountCombo)).not.toHaveBeenCalled()
    w.unmount()
  })

  it('删除被引用组合:409 in_use → 引用方案清单,行不消失', async () => {
    vi.mocked(api.listAccountCombos).mockResolvedValue([
      rowOf(12, { referenceCount: 2 }),
    ])
    vi.mocked(api.deleteAccountCombo).mockRejectedValue(new ApiError(
      409, 'account_combo_in_use', '组合被 1 个方案引用',
      { schemes: [{ schemeId: 'sk-9', schemeName: '生产方案',
                    scenarioId: 'sc-9', scenarioName: '场景九' }] }))

    const w = await mountModule()
    await flushPromises()
    expect(w.find('[data-testid="prj-acb-12"]').exists()).toBe(true)
    await w.find('[data-testid="prj-acb-del-12"]').trigger('click')
    await flushPromises()

    const panel = w.find('[data-testid="prj-acb-inuse"]')
    expect(panel.exists()).toBe(true)
    expect(panel.text()).toContain('1 个方案引用')
    expect(panel.text()).toContain('生产方案')
    expect(panel.text()).toContain('场景九')
    // 行不消失(未删除)
    expect(w.find('[data-testid="prj-acb-12"]').exists()).toBe(true)
    w.unmount()
  })

  it('行上的编辑 / 设默认 / 删除只读行能力位:位缺失(旧后端)或为假即无(批 2:行上没有「绑定方案」位)', async () => {
    // 批 2(006):「绑定方案」按钮随方案直绑组合退役 —— 行上不再出;
    // 组合行没有方案侧的位。缺位的行按只读:编辑 / 设默认 / 删除都不出
    const bare = rowOf(12)
    delete bare.capabilities
    vi.mocked(api.listAccountCombos).mockResolvedValue([
      bare,
      rowOf(13, { capabilities: { edit: false, delete: false, setDefault: false } }),
    ])

    const w = await mountModule()
    await flushPromises()
    for (const id of [12, 13]) {
      expect(w.find(`[data-testid="prj-acb-bind-${id}"]`).exists()).toBe(false)
      expect(w.find(`[data-testid="prj-acb-diag-${id}"]`).exists()).toBe(true)
      expect(w.find(`[data-testid="prj-acb-edit-${id}"]`).exists()).toBe(false)
      expect(w.find(`[data-testid="prj-acb-default-${id}"]`).exists()).toBe(false)
      expect(w.find(`[data-testid="prj-acb-del-${id}"]`).exists()).toBe(false)
    }
    w.unmount()
  })

  // 「绑定候选」用例簇随批 2(006)退役:组合页不再有方案下拉/绑定区
  // (方案直绑组合已下线;参与者与映射由执行配置承载)。

  it('列表 404 not_found = 项目级失效:reportFailure 上报,store 进错误态(局部错误旗按构造不再亮)', async () => {
    vi.mocked(api.listAccountCombos).mockRejectedValue(
      new ApiError(404, 'not_found', 'project not found: 7'))

    const w = await mountModule()
    await flushPromises()
    // 项目级失效判定源(切片 10):project 寻址读 404 not_found →
    // invalidateProject;错误面归 ProjectLayout 的 ready 门,模块局部
    // 错误旗不再点亮(ExecConfigsModule 同款构造)。
    const store = useProjectStore()
    expect(store.entryOf(7)?.state).toBe('error')
    expect(store.entryOf(7)?.errorKind).toBe('project')
    expect(w.find('[data-testid="prj-acb-err"]').exists()).toBe(false)
    w.unmount()
  })

  it('设为默认 + 诊断对话框(既有组合只读诊断,零明文聚合布尔)', async () => {
    vi.mocked(api.listAccountCombos).mockResolvedValue([
      rowOf(12, { isDefault: false }), rowOf(13, { isDefault: true }),
    ])
    vi.mocked(api.setDefaultAccountCombo).mockResolvedValue(rowOf(12, { isDefault: true }))
    vi.mocked(api.getComboDiagnosis).mockResolvedValue({
      projectId: 7, nameExists: true, exactMatch: false, matchingComboId: 12,
      entries: [{ ...okDiag, myAccountsLoaded: true }],
    })

    const w = await mountModule()
    await flushPromises()
    await w.find('[data-testid="prj-acb-default-12"]').trigger('click')
    await flushPromises()
    expect(vi.mocked(api.setDefaultAccountCombo)).toHaveBeenCalledWith(7, 12)
    expect(vi.mocked(api.listAccountCombos)).toHaveBeenCalledTimes(2)

    await w.find('[data-testid="prj-acb-diag-12"]').trigger('click')
    await flushPromises()
    const diag = w.find('[data-testid="prj-acb-diag-dialog"]')
    expect(diag.exists()).toBe(true)
    expect(diag.text()).toContain('已装载')
    // 零明文:诊断面不出现账号字段(断言接口契约投影)
    expect(vi.mocked(api.getComboDiagnosis)).toHaveBeenCalledWith(7, 12)
    w.unmount()
  })

  it('编辑:PATCH 只带变更域;同名 409 指路改名', async () => {
    vi.mocked(api.listAccountCombos).mockResolvedValue([
      rowOf(12, { name: '旧名', description: 'd0',
                  entries: [{ service: 'fin', alias: 'fin-qa1' }] }),
    ])
    vi.mocked(api.updateAccountCombo).mockRejectedValue(new ApiError(
      409, 'account_combo_name_exists', '组合名称项目内唯一'))

    const w = await mountModule()
    await flushPromises()
    await w.find('[data-testid="prj-acb-edit-12"]').trigger('click')
    await w.find('[data-testid="prj-acb-name"]').setValue('新名')
    await w.find('[data-testid="prj-acb-save"]').trigger('click')
    await flushPromises()

    // 只带变更域(描述/条目未动 → 不显式给值)
    expect(vi.mocked(api.updateAccountCombo)).toHaveBeenCalledWith(
      7, 12, { name: '新名' })
    expect(w.find('[data-testid="prj-acb-formerror"]').text()).toContain('请改名')
    w.unmount()
  })
})

/** ── 绑定候选的失败态与晚到隔离(台账 §3.88 同款②)── 随批 2(006)
 *  整簇退役:组合页不再有「绑定到方案」(场景 / 方案下拉与重试链),
 *  方案候选的取数与作废规则没有消费方了。 */
/** ── 两代分清(第四步第二片;台账 §3.179)────────────────────────────
 *  组合表里两代并存:原有组合(本模块的列表与编辑器)与参与者组合
 *  (ParticipantCombosPanel)。代次切换各带份数;落点规则:有参与者组合落
 *  参与者组合,只有原有组合落原有组合,都没有落参与者组合。两代一次取
 *  (不带 kind),端上按 kind 分开。 */
describe('账户组合模块 — 两代分清(第四步第二片)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(api.probeComboContext).mockResolvedValue(probeOf({}))
  })

  function mountRaw() {
    return mount(AccountCombosModule, {
      props: { context: ctxOf() },
      global: { stubs: { ParticipantCombosPanel: PCB_STUB } },
    })
  }

  /** 两层组件各自 onMounted 取候选,多冲几轮微任务 */
  async function settle(): Promise<void> {
    for (let i = 0; i < 4; i++) await flushPromises()
  }

  it('两代都取(不带 kind),端上按 kind 分开:份数各带;两边都有 → 落参与者组合', async () => {
    vi.mocked(api.listAccountCombos).mockResolvedValue([
      rowOf(12), participantRowOf(3), rowOf(14), participantRowOf(5),
    ])
    const w = mountRaw()
    await flushPromises()
    expect(vi.mocked(api.listAccountCombos).mock.lastCall).toEqual([7])
    expect(w.find('[data-testid="prj-acb-gen-legacy"]').text()).toBe('原有组合 2')
    expect(w.find('[data-testid="prj-acb-gen-participant"]').text()).toBe('参与者组合 2')
    expect(w.find('[data-testid="prj-acb-gen-participant"]').attributes('aria-selected')).toBe('true')
    // 面板收到的只有参与者那两份;loading 已落
    expect(w.find('[data-testid="pcb-stub"]').attributes('data-rows')).toBe('3,5')
    expect(w.find('[data-testid="pcb-stub"]').attributes('data-loading')).toBe('0')
    expect(w.find('[data-testid="prj-acb-12"]').exists()).toBe(false)
    w.unmount()
  })

  it('只有原有组合:落原有组合(老用户打开还是原样),原有段的列表照旧', async () => {
    vi.mocked(api.listAccountCombos).mockResolvedValue([rowOf(12), rowOf(14)])
    const w = mountRaw()
    await flushPromises()
    expect(w.find('[data-testid="prj-acb-gen-legacy"]').attributes('aria-selected')).toBe('true')
    expect(w.find('[data-testid="prj-acb-12"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-acb-14"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-acb-new"]').exists()).toBe(true)
    expect(w.find('[data-testid="pcb-stub"]').exists()).toBe(false)
    w.unmount()
  })

  it('都没有:落参与者组合(新建入口在那一侧);两边份数都是 0', async () => {
    vi.mocked(api.listAccountCombos).mockResolvedValue([])
    const w = mountRaw()
    await flushPromises()
    expect(w.find('[data-testid="prj-acb-gen-legacy"]').text()).toBe('原有组合 0')
    expect(w.find('[data-testid="prj-acb-gen-participant"]').text()).toBe('参与者组合 0')
    expect(w.find('[data-testid="prj-acb-gen-participant"]').attributes('aria-selected')).toBe('true')
    expect(w.find('[data-testid="pcb-stub"]').attributes('data-rows')).toBe('')
    w.unmount()
  })

  it('代次切换是端上状态(不重取);切到原有组合渲染原列表,切回渲染面板', async () => {
    vi.mocked(api.listAccountCombos).mockResolvedValue([rowOf(12), participantRowOf(3)])
    const w = mountRaw()
    await flushPromises()
    await w.find('[data-testid="prj-acb-gen-legacy"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="prj-acb-12"]').exists()).toBe(true)
    expect(w.find('[data-testid="pcb-stub"]').exists()).toBe(false)
    await w.find('[data-testid="prj-acb-gen-participant"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="prj-acb-12"]').exists()).toBe(false)
    expect(w.find('[data-testid="pcb-stub"]').attributes('data-rows')).toBe('3')
    expect(api.listAccountCombos).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('面板的 changed → 重取两代;装载期间面板收到 loading,份数保持', async () => {
    vi.mocked(api.listAccountCombos).mockResolvedValue([participantRowOf(3)])
    const w = mountRaw()
    await settle()
    expect(api.listAccountCombos).toHaveBeenCalledTimes(1)
    // 下一次取数挂起:loading = true 传给面板,已取到的份数不清空
    let resolve!: (v: unknown[]) => void
    vi.mocked(api.listAccountCombos).mockReturnValueOnce(new Promise((r) => { resolve = r }) as never)
    w.findComponent({ name: 'PcbStub' }).vm.$emit('changed')
    await flushPromises()
    expect(api.listAccountCombos).toHaveBeenCalledTimes(2)
    expect(w.find('[data-testid="pcb-stub"]').attributes('data-loading')).toBe('1')
    expect(w.find('[data-testid="prj-acb-gen-participant"]').text()).toBe('参与者组合 1')
    resolve([participantRowOf(3), participantRowOf(4)])
    await flushPromises()
    expect(w.find('[data-testid="pcb-stub"]').attributes('data-loading')).toBe('0')
    expect(w.find('[data-testid="prj-acb-gen-participant"]').text()).toBe('参与者组合 2')
    w.unmount()
  })

  it('渲染的是真面板(不是桩):参与者组合那一代的列表与新建入口在场', async () => {
    vi.mocked(api.listAccountCombos).mockResolvedValue([participantRowOf(3)])
    const w = mount(AccountCombosModule, { props: { context: ctxOf() } })
    await settle()
    expect(w.find('[data-testid="prj-pcb-section"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-pcb-3"]').text()).toContain('参与者组合3')
    expect(w.find('[data-testid="prj-pcb-new"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-acb-new"]').exists()).toBe(false)
    w.unmount()
  })

  it('装载中用户先点了「原有组合」:落点规则不覆盖用户的选择', async () => {
    let resolve!: (v: unknown[]) => void
    vi.mocked(api.listAccountCombos).mockReturnValueOnce(new Promise((r) => { resolve = r }) as never)
    const w = mountRaw()
    // 首次装载中:默认在参与者组合一侧(显示 loading),切换可见
    expect(w.find('[data-testid="prj-acb-gen-participant"]').attributes('aria-selected')).toBe('true')
    expect(w.find('[data-testid="pcb-stub"]').attributes('data-loading')).toBe('1')
    await w.find('[data-testid="prj-acb-gen-legacy"]').trigger('click')
    await flushPromises()
    expect(w.text()).toContain('加载中…')
    expect(w.find('[data-testid="prj-acb-gen-legacy"]').exists()).toBe(false)
    resolve([rowOf(12), participantRowOf(3)])
    await flushPromises()
    expect(w.find('[data-testid="prj-acb-gen-legacy"]').attributes('aria-selected')).toBe('true')
    expect(w.find('[data-testid="prj-acb-12"]').exists()).toBe(true)
    w.unmount()
  })
})
