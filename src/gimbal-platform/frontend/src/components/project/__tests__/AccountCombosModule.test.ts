/**
 * AccountCombosModule.test.ts — 账户组合模块钉(UPC M4 切片 13)。
 *
 * 核心验收(计划 §三 切片 13):
 *  · 组合创建与方案绑定分两笔事务,UI 分别显示「组合已创建」「绑定
 *    未保存」;失败时草稿不得显示为已保存(表单保持、对话框不关);
 *  · 重试先在当前项目按 name 查找(probe-context),按 service 排序
 *    比较 {service, alias} 对 —— 完全一致才复用组合进入绑定步
 *    (create 恒一次,不重复建);相同名称但 alias 不同不得误复用;
 *  · 条目诊断拦截保存(aliasRegistered=false 不落库);
 *  · 删除被引用组合 409 in_use → 引用方案清单,行不消失;
 *  · 绑定候选 = 同项目场景(硬同区),blocked 方案不可选;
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
  AccountComboRow, ComboProbeContext,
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
function rowOf(id: number, over: Partial<AccountComboRow> = {}): AccountComboRow {
  return {
    id, projectId: 7, name: `组合${id}`, description: '', isDefault: false,
    revision: 1,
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
    dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
    options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
    repairStatus: 'ready', revision: 3,
    ...over,
  }
}

async function fillAndPickBind(w: ReturnType<typeof mount>): Promise<void> {
  await w.find('[data-testid="prj-acb-name"]').setValue('测试组合')
  await w.find('[data-testid="prj-acb-svc-0"]').setValue('fin')
  await w.find('[data-testid="prj-acb-alias-0"]').setValue('fin-qa1')
  // 绑定候选:同项目场景 → 方案
  await w.find('[data-testid="prj-acb-bind-scenario"]').setValue('sc-1')
  await flushPromises()
  await w.find('[data-testid="prj-acb-bind-scheme"]').setValue('sk-1')
}

function mountModule(context = ctxOf()) {
  return mount(AccountCombosModule, { props: { context } })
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
    vi.mocked(composerApi.listRunSchemes).mockResolvedValue([
      schemeOf('sk-1', { isDefault: true, name: '默认方案' }),
    ])
    vi.mocked(composerApi.updateRunScheme).mockResolvedValue(schemeOf('sk-1'))
  })

  it('两笔事务:组合已建、绑定失败 → 「组合已创建」与「绑定未保存」并列,草稿不显示为已保存', async () => {
    vi.mocked(api.createAccountCombo).mockResolvedValue(rowOf(12, { name: '测试组合' }))
    vi.mocked(composerApi.updateRunScheme).mockRejectedValue(
      new ApiError(409, 'scheme_revision_conflict', '方案已发生变化'))

    const w = mountModule()
    await flushPromises()
    await w.find('[data-testid="prj-acb-new"]').trigger('click')
    await fillAndPickBind(w)
    await w.find('[data-testid="prj-acb-save"]').trigger('click')
    await flushPromises()

    // tx1:创建恰一次;tx2:按 wire 整包 + accountComboId + CAS
    expect(vi.mocked(api.createAccountCombo)).toHaveBeenCalledTimes(1)
    expect(vi.mocked(composerApi.updateRunScheme)).toHaveBeenCalledTimes(1)
    expect(vi.mocked(composerApi.updateRunScheme).mock.calls[0]?.[0]).toBe('sc-1')
    expect(vi.mocked(composerApi.updateRunScheme).mock.calls[0]?.[1]).toBe('sk-1')
    expect(vi.mocked(composerApi.updateRunScheme).mock.calls[0]?.[2])
      .toEqual(expect.objectContaining({
        accountComboId: 12, expectedRevision: 3, name: '默认方案',
      }))

    // 两个状态横幅分别显示(一个组合事实、一个绑定事实)
    expect(w.find('[data-testid="prj-acb-created"]').text()).toContain('组合已创建')
    expect(w.find('[data-testid="prj-acb-created"]').text()).toContain('测试组合')
    expect(w.find('[data-testid="prj-acb-binderror"]').text()).toContain('绑定未保存')

    // 草稿不得显示为已保存:对话框仍在,表单原样,重试入口在场
    expect(w.find('[data-testid="prj-acb-dialog"]').exists()).toBe(true)
    expect((w.find('[data-testid="prj-acb-name"]').element as HTMLInputElement).value)
      .toBe('测试组合')
    expect(w.find('[data-testid="prj-acb-retry"]').exists()).toBe(true)
    // 组合已在库 → 列表刷新(第二次拉取)
    expect(vi.mocked(api.listAccountCombos)).toHaveBeenCalledTimes(2)
    w.unmount()
  })

  it('重试:先探测,同名同条目 exactMatch 才复用(create 恒一次)进入绑定步', async () => {
    vi.mocked(api.createAccountCombo).mockResolvedValue(rowOf(12, { name: '测试组合' }))
    vi.mocked(composerApi.updateRunScheme)
      .mockRejectedValueOnce(new ApiError(409, 'scheme_revision_conflict', '方案已变化'))
      .mockResolvedValueOnce(schemeOf('sk-1'))
    // 首次探测:同名不存在;重试探测:同名同条目 → exactMatch
    vi.mocked(api.probeComboContext)
      .mockResolvedValueOnce(probeOf({}))
      .mockResolvedValueOnce(probeOf({
        nameExists: true, exactMatch: true, matchingComboId: 12,
      }))

    const w = mountModule()
    await flushPromises()
    await w.find('[data-testid="prj-acb-new"]').trigger('click')
    await fillAndPickBind(w)
    await w.find('[data-testid="prj-acb-save"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="prj-acb-binderror"]').exists()).toBe(true)

    await w.find('[data-testid="prj-acb-retry"]').trigger('click')
    await flushPromises()

    // 重试先探测(第二次),create 恒一次 —— 不重复建同名组合
    expect(vi.mocked(api.probeComboContext)).toHaveBeenCalledTimes(2)
    expect(vi.mocked(api.probeComboContext).mock.lastCall?.[1]).toEqual({
      name: '测试组合', entries: [{ service: 'fin', alias: 'fin-qa1' }],
    })
    expect(vi.mocked(api.createAccountCombo)).toHaveBeenCalledTimes(1)
    // 绑定步重试:重取方案(fresh revision)后成功 → 关闭对话框
    // (3 次 = 选择场景时装载 1 + 首次绑定 2 + 重试绑定 3)
    expect(vi.mocked(composerApi.listRunSchemes)).toHaveBeenCalledTimes(3)
    expect(vi.mocked(composerApi.updateRunScheme)).toHaveBeenCalledTimes(2)
    expect(vi.mocked(composerApi.updateRunScheme).mock.calls[1]?.[2])
      .toEqual(expect.objectContaining({ accountComboId: 12 }))
    expect(w.find('[data-testid="prj-acb-dialog"]').exists()).toBe(false)
    w.unmount()
  })

  it('相同名称但 alias 不同 → 不得误复用(拦下指路改名,create 不发)', async () => {
    vi.mocked(api.probeComboContext).mockResolvedValue(probeOf({
      nameExists: true, exactMatch: false, matchingComboId: null,
    }))

    const w = mountModule()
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

    const w = mountModule()
    await flushPromises()
    await w.find('[data-testid="prj-acb-new"]').trigger('click')
    await w.find('[data-testid="prj-acb-name"]').setValue('测试组合')
    await w.find('[data-testid="prj-acb-svc-0"]').setValue('fin')
    await w.find('[data-testid="prj-acb-alias-0"]').setValue('fin-qa1')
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

    const w = mountModule()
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

  it('行上的编辑 / 设默认 / 删除只读行能力位:位缺失(旧后端)或为假即无;绑定方案不看行位', async () => {
    // 组合行上没有「绑定方案」这一位(写在方案那一侧):项目级的 content.write
    // 为真就出。缺位的行按只读:编辑 / 设默认 / 删除都不出
    const bare = rowOf(12)
    delete bare.capabilities
    vi.mocked(api.listAccountCombos).mockResolvedValue([
      bare,
      rowOf(13, { capabilities: { edit: false, delete: false, setDefault: false } }),
    ])

    const w = mountModule()
    await flushPromises()
    for (const id of [12, 13]) {
      expect(w.find(`[data-testid="prj-acb-bind-${id}"]`).exists()).toBe(true)
      expect(w.find(`[data-testid="prj-acb-diag-${id}"]`).exists()).toBe(true)
      expect(w.find(`[data-testid="prj-acb-edit-${id}"]`).exists()).toBe(false)
      expect(w.find(`[data-testid="prj-acb-default-${id}"]`).exists()).toBe(false)
      expect(w.find(`[data-testid="prj-acb-del-${id}"]`).exists()).toBe(false)
    }
    w.unmount()
  })

  it('绑定候选:同项目场景;blocked 方案禁选;绑定成功后刷新', async () => {
    vi.mocked(api.listAccountCombos).mockResolvedValue([rowOf(12)])
    vi.mocked(composerApi.listRunSchemes).mockResolvedValue([
      schemeOf('sk-1', { isDefault: true, name: '默认方案' }),
      schemeOf('sk-2', { name: '待修复方案', repairStatus: 'blocked' }),
    ])

    const w = mountModule()
    await flushPromises()
    await w.find('[data-testid="prj-acb-bind-12"]').trigger('click')
    await flushPromises()

    // 场景候选 = 当前项目(listProjectScenarios 项目路径)
    expect(vi.mocked(composerApi.listProjectScenarios)).toHaveBeenCalledWith(
      7, expect.objectContaining({ page: 1 }))
    await w.find('[data-testid="prj-acb-bind-scenario"]').setValue('sc-1')
    await flushPromises()
    expect(vi.mocked(composerApi.listRunSchemes)).toHaveBeenCalledWith('sc-1')

    // blocked 方案 option disabled(待修复须经方案工作台修复命令)
    const schemeSel = w.find('[data-testid="prj-acb-bind-scheme"]')
    const blockedOpt = schemeSel.findAll('option')
      .find((o) => o.element.value === 'sk-2')
    expect(blockedOpt).toBeDefined()
    expect(blockedOpt!.element.disabled).toBe(true)

    await schemeSel.setValue('sk-1')
    await w.find('[data-testid="prj-acb-save"]').trigger('click')
    await flushPromises()
    expect(vi.mocked(composerApi.updateRunScheme)).toHaveBeenCalledWith(
      'sc-1', 'sk-1',
      expect.objectContaining({ accountComboId: 12, expectedRevision: 3 }))
    expect(w.find('[data-testid="prj-acb-dialog"]').exists()).toBe(false)
    w.unmount()
  })

  it('列表 404 not_found = 项目级失效:reportFailure 上报,store 进错误态(局部错误旗按构造不再亮)', async () => {
    vi.mocked(api.listAccountCombos).mockRejectedValue(
      new ApiError(404, 'not_found', 'project not found: 7'))

    const w = mountModule()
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

    const w = mountModule()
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

    const w = mountModule()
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

/** ── 绑定候选的失败态与晚到隔离(台账 §3.88 同款②)─────────────────
 *  修前两处 catch 落空:失败显示成「该场景暂无运行方案。」/候选空白。
 *  现在失败显性成错误行 + 就地重试;切场景后晚到响应作废。 */
describe('账户组合 — 绑定候选失败态(§3.88 同款②)', () => {
  function deferred<T>(): { promise: Promise<T>; resolve: (v: T) => void } {
    let resolve!: (v: T) => void
    const promise = new Promise<T>((res) => { resolve = res })
    return { promise, resolve }
  }

  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(api.listAccountCombos).mockResolvedValue([rowOf(12)])
    vi.mocked(api.probeComboContext).mockResolvedValue(probeOf({}))
    vi.mocked(composerApi.listProjectScenarios).mockResolvedValue({
      items: [{ meta: { scenarioId: 'sc-1', name: '场景一' } }],
      total: 1, page: 1, pageSize: 100,
    } as never)
    vi.mocked(composerApi.listRunSchemes).mockResolvedValue([])
  })

  async function openBind() {
    const w = mountModule()
    await flushPromises()
    await w.find('[data-testid="prj-acb-bind-12"]').trigger('click')
    await flushPromises()
    return w
  }

  it('场景候选加载失败:错误行 + 重试;重试成功补齐候选', async () => {
    vi.mocked(composerApi.listProjectScenarios).mockRejectedValueOnce(new Error('网络不通'))
    const w = await openBind()

    const err = w.find('[data-testid="prj-acb-bind-scenario-err"]')
    expect(err.exists()).toBe(true)
    expect(err.text()).toContain('网络不通')
    expect(w.find('[data-testid="prj-acb-bind-scenario-retry"]').exists()).toBe(true)

    await w.find('[data-testid="prj-acb-bind-scenario-retry"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="prj-acb-bind-scenario-err"]').exists()).toBe(false)
    expect(w.findAll('[data-testid="prj-acb-bind-scenario"] option').map((o) => o.text()))
      .toContain('场景一')
    w.unmount()
  })

  it('方案候选加载失败不再冒充「该场景暂无运行方案」:错误行 + 重试补齐', async () => {
    vi.mocked(composerApi.listRunSchemes).mockRejectedValueOnce(new Error('方案拉取失败'))
    const w = await openBind()

    await w.find('[data-testid="prj-acb-bind-scenario"]').setValue('sc-1')
    await flushPromises()
    const err = w.find('[data-testid="prj-acb-bind-scheme-err"]')
    expect(err.exists()).toBe(true)
    expect(err.text()).toContain('方案拉取失败')
    // 失败 ≠ 没有:「该场景暂无运行方案。」不出现
    expect(w.text()).not.toContain('该场景暂无运行方案')

    vi.mocked(composerApi.listRunSchemes).mockResolvedValueOnce([
      schemeOf('sk-1', { isDefault: true }),
    ])
    await w.find('[data-testid="prj-acb-bind-scheme-retry"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="prj-acb-bind-scheme-err"]').exists()).toBe(false)
    expect(w.findAll('[data-testid="prj-acb-bind-scheme"] option').map((o) => o.text()))
      .toEqual(['— 选择运行方案 —', '方案sk-1(默认)'])
    w.unmount()
  })

  it('切场景后,前一次的晚到方案响应作废', async () => {
    vi.mocked(composerApi.listProjectScenarios).mockResolvedValue({
      items: [
        { meta: { scenarioId: 'sc-1', name: '场景A' } },
        { meta: { scenarioId: 'sc-2', name: '场景B' } },
      ],
      total: 2, page: 1, pageSize: 100,
    } as never)
    const a = deferred<SchemeV2[]>()
    const b = deferred<SchemeV2[]>()
    vi.mocked(composerApi.listRunSchemes)
      .mockReturnValueOnce(a.promise)
      .mockReturnValueOnce(b.promise)

    const w = await openBind()
    await w.find('[data-testid="prj-acb-bind-scenario"]').setValue('sc-1')
    await w.find('[data-testid="prj-acb-bind-scenario"]').setValue('sc-2')
    // A 的晚到响应这时才回来:作废,不写进 B 的下拉
    a.resolve([schemeOf('sk-a')])
    await flushPromises()
    expect(w.findAll('[data-testid="prj-acb-bind-scheme"] option').map((o) => o.text()))
      .toEqual(['加载方案中…'])

    b.resolve([schemeOf('sk-b', { isDefault: true })])
    await flushPromises()
    expect(w.findAll('[data-testid="prj-acb-bind-scheme"] option').map((o) => o.text()))
      .toEqual(['— 选择运行方案 —', '方案sk-b(默认)'])
    w.unmount()
  })
})
