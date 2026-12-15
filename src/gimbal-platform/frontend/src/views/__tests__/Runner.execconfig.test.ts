/**
 * Runner.vue 执行配置选择器(执行配置分层②)— 启动条整批共用的执行
 * 上下文:不选 = 项目默认配置生效(不带 execConfigId);选定 → 逐条
 * runScenario 都带 execConfigId(值 = 选定行 id)。
 *
 * 第 0 批收尾:预检随同一个选择下发(后端按派发同序解析,省略 = 项目
 * 默认行),换选择整队重跑;配置不可用(execConfigError)在预检行说明
 * 原因并指回启动条下拉,不再说「换一个方案」。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import Runner from '@/views/Runner.vue'
import { precheckRun, runScenario } from '@/api/scenario-composer'
import type { PrecheckResult } from '@/api/scenario-composer'

vi.mock('@/api/scenario-composer', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/scenario-composer')>()
  return {
    ...orig,
    listScenarioOptions: vi.fn().mockResolvedValue({
      items: [{ scenarioId: 'sc-1', name: '场景一', visibility: 'private' }],
      total: 1,
    }),
    // 方案 wire 的必填键给全:执行器按方案原值展平默认方案的绑定与参数
    // (预检与发起同源),不再只读自建方案的
    listRunSchemes: vi.fn().mockResolvedValue([
      { schemeId: 'default', name: '默认', isDefault: true, dataSetSelection: [],
        injectionEntryIds: [], serviceBindings: {}, options: {} },
    ]),
    precheckRun: vi.fn(),
    runScenario: vi.fn().mockResolvedValue({ runId: 'r', executionId: 1 }),
  }
})

vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: vi.fn().mockResolvedValue([
    { id: 5, name: '商户B视角', isDefault: true, environmentId: null,
      systems: [] },
    { id: 8, name: '审计视角', isDefault: false, environmentId: 2,
      systems: [] },
  ]),
}))

vi.mock('@/composables/useRunAssembly', async (importOriginal) => {
  // 只桩装配体本身;buildRunRequest(发起请求的拼装)用原模块的
  const orig = await importOriginal<typeof import('@/composables/useRunAssembly')>()
  const { ref } = await import('vue')
  return {
    ...orig,
    useRunAssembly: () => ({
      load: vi.fn().mockResolvedValue(undefined),
      loading: ref(false), loadError: ref(''),
      scenario: ref(null), schemes: ref([]), dataSets: ref([]),
      registry: ref({ entries: [] }), serviceRows: ref([]),
      stepNames: ref([]), surface: { deadIds: ref([]) },
    }),
  }
})

function pc(over: Partial<PrecheckResult> = {}): PrecheckResult {
  return {
    scenarioId: 'sc-1', schemeId: 'default', found: true,
    schemeFound: true, schemeValid: true,
    deadDatasetIds: [], danglingEntryIds: [], unboundServices: [],
    builtinAuthShadowed: [], ...over,
  }
}

const CFG_NOT_FOUND = {
  code: 'exec_config_not_found', message: 'exec config not found: 8',
}

/** attach:挂到文档上 —— 要验焦点(focus 对脱离文档的元素不生效) */
function mountRunner({ attach = false } = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { template: '<div/>' } },
      { path: '/executions', component: { template: '<div/>' } }],
  })
  return mount(Runner, {
    ...(attach ? { attachTo: document.body } : {}),
    global: { plugins: [router], stubs: { RunConfigPanel: true, QTip: true } },
  })
}

/** 挂载并入队一条(入队即预检一次);预检的返回由调用方先行设定 */
async function mountAndQueue() {
  vi.mocked(precheckRun).mockResolvedValue([pc()])
  const w = mountRunner()
  await flushPromises()
  await w.get('[data-testid="runner-open-picker"]').trigger('click')
  await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
  await flushPromises()
  return w
}

describe('Runner 执行配置选择器(分层②)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('选择器列出本人配置(默认行带「默认」标);不选 = 默认链', async () => {
    const w = await mountAndQueue()
    const sel = w.get('[data-testid="runner-exec-config"]')
    const options = sel.findAll('option').map((o) => o.text())
    expect(options).toEqual(['(默认链)', '商户B视角(默认)', '审计视角'])
    w.unmount()
  })

  it('选定 → 逐条发起带 execConfigId;不选 → 不带', async () => {
    const w = await mountAndQueue()
    // 默认链:载荷无 execConfigId
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await flushPromises()
    expect(runScenario).toHaveBeenCalledWith(
      expect.not.objectContaining({ execConfigId: expect.anything() }))

    // 重新入队(发起后队列清空;picker 仍开着,不必再开)→ 显式选定 8 号
    await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="runner-exec-config"]').setValue('8')
    await flushPromises()   // 换配置 = 整队重跑预检,落定后才可发起
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await flushPromises()
    expect(runScenario).toHaveBeenLastCalledWith(
      expect.objectContaining({ execConfigId: 8 }))
    w.unmount()
  })

  it('预检与发起带同一个执行配置:选定 → 整队重跑并带 execConfigId;改回默认链 → 不带', async () => {
    const w = await mountAndQueue()
    // 入队时没选配置:预检不带(后端按项目默认行预检);绑定与凭证来源照常带
    expect(precheckRun).toHaveBeenCalledTimes(1)
    expect(precheckRun).toHaveBeenLastCalledWith([{
      scenarioId: 'sc-1', schemeId: 'default',
      serviceBindings: {}, credentialSource: 'personal',
    }])

    await w.get('[data-testid="runner-exec-config"]').setValue('8')
    await flushPromises()
    expect(precheckRun).toHaveBeenLastCalledWith([{
      scenarioId: 'sc-1', schemeId: 'default', execConfigId: 8,
      serviceBindings: {}, credentialSource: 'personal',
    }])
    expect(w.text()).toContain('预检通过')
    // 右栏运行面板拿到同一个配置(它再透传给生效预览)
    expect(w.findComponent({ name: 'RunConfigPanel' }).props('execConfigId')).toBe(8)

    await w.get('[data-testid="runner-exec-config"]').setValue('')
    await flushPromises()
    expect(precheckRun).toHaveBeenLastCalledWith([{
      scenarioId: 'sc-1', schemeId: 'default',
      serviceBindings: {}, credentialSource: 'personal',
    }])
    expect(w.findComponent({ name: 'RunConfigPanel' }).props('execConfigId')).toBe(null)
    w.unmount()
  })
})

describe('Runner 预检行 · 执行配置不可用(execConfigError)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('选定的配置不可用 → 说明原因、指回启动条下拉;不说「换一个方案」也不指向方案工作台', async () => {
    // 选了 8 号才不可用;不选(项目默认行)时照常可跑
    vi.mocked(precheckRun).mockImplementation(async ([it]) => [
      it?.execConfigId === 8
        ? pc({ schemeValid: false, execConfigError: CFG_NOT_FOUND })
        : pc()])
    const w = mountRunner({ attach: true })
    await flushPromises()
    await w.get('[data-testid="runner-open-picker"]').trigger('click')
    await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
    await flushPromises()
    expect(w.text()).toContain('预检通过')

    await w.get('[data-testid="runner-exec-config"]').setValue('8')
    await flushPromises()
    const line = w.get('[data-testid="precheck-0"]')
    const err = line.get('[data-testid="runner-exec-config-error"]')
    expect(err.text()).toContain('选定的执行配置不可用')
    expect(err.text()).toContain('发起会被同样拒绝')
    expect(err.text()).toContain('改回「(默认链)」')
    expect(err.text()).not.toContain('exec config not found')   // 后端原文不给用户看
    expect(line.text()).not.toContain('这个方案跑不了')
    expect(line.find('a[href]').exists()).toBe(false)
    // 唯一一条被阻断 → 不可发起
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()

    // 修复入口不跳页:焦点交给启动条下拉
    await line.get('[data-testid="runner-exec-config-fix"]').trigger('click')
    expect(document.activeElement).toBe(w.get('[data-testid="runner-exec-config"]').element)
    w.unmount()
  })

  it('没选配置时项目默认行不可用 → 文案说项目默认执行配置', async () => {
    vi.mocked(precheckRun).mockImplementation(async ([it]) => [
      it?.execConfigId == null
        ? pc({ schemeValid: false, execConfigError: CFG_NOT_FOUND })
        : pc()])
    const w = mountRunner()
    await flushPromises()
    await w.get('[data-testid="runner-open-picker"]').trigger('click')
    await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
    await flushPromises()
    const err = w.get('[data-testid="runner-exec-config-error"]')
    expect(err.text()).toContain('项目默认执行配置不可用')
    expect(err.text()).toContain('显式选一套你有权使用的配置')
    expect(err.text()).not.toContain('改回「(默认链)」')
    w.unmount()
  })

  it('换配置后,上一套配置晚到的预检结论不覆盖新选择', async () => {
    let resolveStale!: (v: PrecheckResult[]) => void
    const stale = new Promise<PrecheckResult[]>((r) => { resolveStale = r })
    vi.mocked(precheckRun).mockReset()
    vi.mocked(precheckRun).mockResolvedValue([pc()])
    vi.mocked(precheckRun).mockImplementationOnce(() => stale)   // 入队那次:悬着
    const w = mountRunner()
    await flushPromises()
    await w.get('[data-testid="runner-open-picker"]').trigger('click')
    await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
    await flushPromises()
    expect(w.text()).toContain('预检中')

    // 选定 8 号 → 重跑,新结论(可跑)先落定
    await w.get('[data-testid="runner-exec-config"]').setValue('8')
    await flushPromises()
    expect(w.text()).toContain('预检通过')

    // 没带配置的那次此刻才回来,且带的是坏消息 —— 必须被丢弃
    resolveStale([pc({ schemeValid: false, execConfigError: CFG_NOT_FOUND })])
    await flushPromises()
    expect(w.text()).toContain('预检通过')
    expect(w.find('[data-testid="runner-exec-config-error"]').exists()).toBe(false)
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeUndefined()
    w.unmount()
  })
})
