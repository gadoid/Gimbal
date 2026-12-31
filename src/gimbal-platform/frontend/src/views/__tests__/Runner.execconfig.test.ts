/**
 * Runner.vue 执行配置选择器(执行配置分层②)— 启动条整批共用的执行
 * 上下文:不选 = 默认链(不带 execConfigId,逐条各按自己的方案固定 >
 * 项目默认);选定 → 逐条 runScenario 都带 execConfigId(值 = 选定行 id)。
 *
 * 第 0 批收尾:预检随同一个选择下发(后端按派发同序解析,省略 = 项目
 * 默认行),换选择整队重跑;配置不可用(execConfigError)在预检行说明
 * 原因并指回启动条下拉,不再说「换一个方案」。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import {
  listRunSchemes, listScenarioOptions, precheckRun, runScenario,
} from '@/api/scenario-composer'
import type { PrecheckResult } from '@/api/scenario-composer'
import { toast } from '@/utils/toast'
import { mountAndQueueStubbedPanel, mountRunner, pc } from '@/test-utils/runner'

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

const CFG_NOT_FOUND = {
  code: 'exec_config_not_found', message: 'exec config not found: 8',
}

describe('Runner 执行配置选择器(分层②)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('选择器列出本人配置(默认行带「默认」标);不选 = 默认链', async () => {
    const w = await mountAndQueueStubbedPanel(pc())
    const sel = w.get('[data-testid="runner-exec-config"]')
    const options = sel.findAll('option').map((o) => o.text())
    expect(options).toEqual(['(默认链)', '商户B视角(默认)', '审计视角'])
    w.unmount()
  })

  it('帮助提示说清默认链(方案固定 > 项目默认),不再说「不选 = 项目的默认配置生效」', async () => {
    const w = await mountAndQueueStubbedPanel(pc())
    // 夹具把 QTip 桩掉:说明文字在桩元素的 text 属性上
    const tip = w.findAll('q-tip-stub')
      .map((el) => el.attributes('text') ?? '')
      .find((t) => t.startsWith('执行配置 ='))
    expect(tip).toBeDefined()
    expect(tip).toContain('不选 = 默认链,逐条各按自己的')
    expect(tip).toContain('方案固定了执行配置的,用固定的那一套')
    expect(tip).toContain('同一批里各条的方案固定可以不同,用的配置也就不同')
    expect(tip).not.toContain('不选 = 项目的默认配置生效')
    w.unmount()
  })

  it('选定 → 逐条发起带 execConfigId;不选 → 不带', async () => {
    const w = await mountAndQueueStubbedPanel(pc())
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
    const w = await mountAndQueueStubbedPanel(pc())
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
    const w = mountRunner({ stubPanel: true, attach: true })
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
    const w = mountRunner({ stubPanel: true })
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
    const w = mountRunner({ stubPanel: true })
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

describe('Runner 预检行 · 参与者(映射来源第二步第二片)', () => {
  // 场景声明的参与者(步骤的执行人)在所选取的执行配置里没有匹配身份条目:预检
  // participantGaps 非空、schemeValid=false,派发在同一处 409 participant_unmapped。
  // 此前执行器没有专门的行,落进兜底的「这个方案跑不了,换一个方案就能跑」并
  // 指去方案工作台(第七份评审 P2-01)—— 问题不在方案,在执行配置的绑定。
  const GAPS = [
    { key: 'creator', display: '制单人', service: 'fin.order', label: 'p-creator-fin-order' },
    { key: 'auditor', display: '审核人', service: 'fin.audit', label: 'p-auditor-fin-audit' },
  ]
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  /** 与上面的 mountAndQueue 同一流程,但预检的返回由调用方先行设定(不覆盖) */
  async function queueWith(res: PrecheckResult[]) {
    vi.mocked(precheckRun).mockResolvedValue(res)
    const w = mountRunner({ stubPanel: true })
    await flushPromises()
    await w.get('[data-testid="runner-open-picker"]').trigger('click')
    await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
    await flushPromises()
    return w
  }

  it('缺口:未过,逐个点名「参与者 × 服务」,去处是执行配置 —— 不再说「换一个方案就能跑」', async () => {
    const w = await queueWith([pc({ schemeValid: false, participantGaps: GAPS })])
    expect(w.get('[data-testid="precheck-0"]').text()).toContain('预检未过')
    const line = w.get('[data-testid="runner-participant-gaps"]')
    expect(line.text()).toContain('2 个参与者')
    expect(line.text()).toContain('制单人(creator)× fin.order')
    expect(line.text()).toContain('审核人(auditor)× fin.audit')
    expect(line.text()).toContain('发起会被拦(409)')
    expect(w.text()).not.toContain('换一个方案就能跑')
    expect(w.text()).not.toContain('去方案工作台')
    // 没显式选配置(默认链):说清生效的是项目默认配置,去处 = 我的执行配置
    expect(line.text()).toContain('没显式选配置时用的是项目默认配置')
    expect(line.get('a').attributes('href')).toBe('/profile/exec-configs')
    expect(w.get('[data-testid="runner-launch"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it('显式选了执行配置:点名是哪一套,提示在这套里绑定', async () => {
    const w = await queueWith([pc({ schemeValid: false, participantGaps: GAPS })])
    await w.get('[data-testid="runner-exec-config"]').setValue('8')
    await flushPromises()
    const line = w.get('[data-testid="runner-participant-gaps"]')
    expect(line.text()).toContain('审计视角')
    expect(line.text()).toContain('在这套配置里')
    expect(line.text()).not.toContain('项目默认')
    expect(line.get('a').attributes('href')).toBe('/profile/exec-configs')
    w.unmount()
  })

  it('方案固定的那一套缺映射(Q04):点名是方案固定的那套,去处是方案工作台', async () => {
    const w = await queueWith([pc({
      schemeValid: false, participantGaps: GAPS, execConfigId: 8, execConfigSource: 'scheme' })])
    const line = w.get('[data-testid="runner-participant-gaps"]')
    expect(line.text()).toContain('方案固定的执行配置「审计视角」')
    expect(line.text()).not.toContain('没显式选配置时用的是项目默认配置')
    // 改绑定不够 —— 固定本身是方案的事:去处是方案工作台,不是我的执行配置
    expect(line.get('a').attributes('href')).toBe('/scenarios/sc-1/schemes?scheme=default')
    w.unmount()
  })

  it('标签与登记的身份条目同名(contextError participant_label_conflict)→ 说清改名其一', async () => {
    const w = await queueWith([pc({
      schemeValid: false,
      contextError: {
        code: 'participant_label_conflict', labels: ['p-creator-fin-order'],
      },
    })])
    const line = w.get('[data-testid="runner-context-error"]')
    // 旧后端 / 不带 message:兜底点名标签
    expect(line.text()).toContain('p-creator-fin-order')
    expect(line.text()).toContain('发起会被同样拒绝')
    // 这一种没有能直达的去处(改哪一边都行):这一行只有「重新预检」,没有指去
    // 方案工作台 / 执行配置的链接
    const links = w.get('[data-testid="precheck-0"]').findAll('a').map((a) => a.text())
    expect(links).toHaveLength(1)
    expect(links[0]).toContain('重新预检')
    expect(w.text()).not.toContain('去方案工作台')
    w.unmount()
    // 带 message(后端 clash_message):原样转述,不另造一套说法
    const w2 = await queueWith([pc({
      schemeValid: false,
      contextError: {
        code: 'participant_label_conflict', labels: ['p-creator-fin-order'],
        message: '以下名字既是场景声明的参与者标签、又是登记的身份条目,无从判断步骤引用的是哪一个;'
          + '请改名其一(场景里的参与者键 / 服务名,或身份条目名): p-creator-fin-order',
      },
    })])
    expect(w2.get('[data-testid="runner-context-error"]').text())
      .toContain('请改名其一')
    w2.unmount()
  })

  it('绑定失效(contextError participant_binding_stale)→ 指去执行配置重新绑定', async () => {
    const w = await queueWith([pc({
      schemeValid: false,
      contextError: {
        code: 'participant_binding_stale',
        message: '执行配置里的参与者绑定已失效,请到执行配置里重新绑定: '
          + '参与者 creator(制单人)在服务 fin.order 上绑定的身份条目 merchant-b 已不存在',
      },
    })])
    const line = w.get('[data-testid="runner-context-error"]')
    // 后端的话原样转述一遍(不重复「请到执行配置里重新绑定」)
    expect(line.text()).toContain('merchant-b 已不存在')
    expect(line.text()).toContain('发起会被同样拒绝')
    expect(line.text()).not.toContain('执行配置里重新绑定;')
    // 链接是这一行的兄弟节点
    const link = w.get('[data-testid="precheck-0"]').get('a')
    expect(link.text()).toContain('去执行配置里重新绑定')
    expect(link.attributes('href')).toBe('/profile/exec-configs')
    expect(w.text()).not.toContain('去方案工作台')
    w.unmount()
  })

  it('没有参与者缺口(清单为空 / 旧后端无该字段)→ 不出这一行', async () => {
    const w = await queueWith([pc({ participantGaps: [] })])
    expect(w.find('[data-testid="runner-participant-gaps"]').exists()).toBe(false)
    w.unmount()
    const w2 = await queueWith([pc({ participantGaps: undefined })])
    expect(w2.find('[data-testid="runner-participant-gaps"]').exists()).toBe(false)
    w2.unmount()
  })
})

// ── 改造计划 S11(台账 §3.202;收敛稿 §3 第 3 条「旧方案仍按既有规则解析……与新方案混批时
//    先拆出旧方案单独确认,首版不混跑」;S08 留下的「执行器队列的混批仍会盖过旧兼容方案」)──
describe('Runner 混批 · 旧兼容方案不套启动条的执行配置,与新方案分开发起', () => {
  /** 旧兼容方案:自带服务绑定(读面 compatKind = compat) */
  const LEGACY = {
    schemeId: 'default', name: '默认', isDefault: true, dataSetSelection: [],
    injectionEntryIds: [], serviceBindings: { 'svc-a': { alias: 'a-uat' } }, options: {},
    compatKind: 'compat', compatReasons: ['bindings'],
  }
  const FRESH = {
    ...LEGACY, serviceBindings: {}, compatKind: 'new', compatReasons: [],
  }
  const queued = async (w: ReturnType<typeof mountRunner>, sids: string[]) => {
    for (const sid of sids) {
      await w.get(`[data-testid="runner-add-btn-${sid}"]`).trigger('click')
      await flushPromises()
    }
  }
  /** 两条场景:sc-new 的默认方案是新方案、sc-old 的是旧兼容方案;预检按条回「通过」 */
  async function mountPicker(items: Array<{ scenarioId: string; legacy: boolean }>) {
    vi.mocked(listScenarioOptions).mockResolvedValue({
      items: items.map((it) => ({ scenarioId: it.scenarioId, name: it.scenarioId, visibility: 'private' })),
      total: items.length,
    } as never)
    vi.mocked(listRunSchemes).mockImplementation(async (sid) =>
      [items.find((it) => it.scenarioId === sid)?.legacy ? LEGACY : FRESH] as never)
    vi.mocked(precheckRun).mockImplementation(async ([it]) =>
      [pc(it?.schemeId ?? 'default', { scenarioId: it?.scenarioId ?? 'sc-1' })])
    const w = mountRunner({ stubPanel: true })
    await flushPromises()
    await w.get('[data-testid="runner-open-picker"]').trigger('click')
    return w
  }
  const lastBodies = () => vi.mocked(precheckRun).mock.calls.map((c) => c[0][0])
  const launched = () => vi.mocked(runScenario).mock.calls.map((c) => c[0])

  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.spyOn(toast, 'warning').mockReturnValue(undefined as never)
    vi.spyOn(toast, 'success').mockReturnValue(undefined as never)
  })

  it('启动条显式选了配置:旧兼容方案那一条的预检与发起都不带执行配置键(保持它自己的条件);新方案照带', async () => {
    const w = await mountPicker([{ scenarioId: 'sc-new', legacy: false }, { scenarioId: 'sc-old', legacy: true }])
    await queued(w, ['sc-new', 'sc-old'])
    await w.get('[data-testid="runner-exec-config"]').setValue('8')
    await flushPromises()
    const bodies = lastBodies().slice(-2)
    expect(bodies.find((b) => b.scenarioId === 'sc-new')).toMatchObject({ execConfigId: 8 })
    const old = bodies.find((b) => b.scenarioId === 'sc-old')!
    expect(old).not.toHaveProperty('execConfigId')
    expect(old).not.toHaveProperty('execConfigMode')
    expect(old.serviceBindings).toEqual({ 'svc-a': { alias: 'a-uat' } })   // 方案自带的绑定照带
    // 发起:混批时主键只发新方案那一条;旧方案那条留在队列,之后(不再混批)由主键发,同样不带配置键
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await flushPromises()
    expect(launched()).toHaveLength(1)
    expect(launched()[0]).toMatchObject({ scenarioId: 'sc-new', execConfigId: 8 })
    expect(w.find('[data-testid="runner-launch-compat"]').exists()).toBe(false)   // 只剩旧方案 = 不再混批
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await flushPromises()
    expect(launched()).toHaveLength(2)
    expect(launched()[1]).toMatchObject({ scenarioId: 'sc-old' })
    expect(launched()[1]).not.toHaveProperty('execConfigId')
    w.unmount()
  })

  it('混批时点「单独发起旧兼容方案」:单独一个批次、不带配置键;新方案仍在队列,主键文案随之变', async () => {
    const w = await mountPicker([{ scenarioId: 'sc-new', legacy: false }, { scenarioId: 'sc-old', legacy: true }])
    await queued(w, ['sc-new', 'sc-old'])
    await w.get('[data-testid="runner-exec-config"]').setValue('8')
    await flushPromises()
    await w.get('[data-testid="runner-launch-compat"]').trigger('click')
    await flushPromises()
    expect(launched()).toHaveLength(1)
    expect(launched()[0]).toMatchObject({ scenarioId: 'sc-old' })
    expect(launched()[0]).not.toHaveProperty('execConfigId')
    expect(toast.warning).toHaveBeenCalledWith(expect.objectContaining({
      message: expect.stringContaining('这批是旧兼容方案'),
    }))
    expect(w.findAll('[data-testid^="queue-item-"]')).toHaveLength(1)
    expect(w.get('[data-testid="runner-launch"]').text()).toContain('启动可跑的 1 条')
    w.unmount()
  })

  it('混批:启动条说明「与新方案分开发起」、主键只发新方案(旧方案的留在队列)、另出「单独发起旧方案」键', async () => {
    const w = await mountPicker([{ scenarioId: 'sc-new', legacy: false }, { scenarioId: 'sc-old', legacy: true }])
    await queued(w, ['sc-new', 'sc-old'])
    expect(w.get('[data-testid="runner-launch"]').text()).toContain('启动新方案 1 条')
    expect(w.find('[data-testid="runner-launch-compat"]').exists()).toBe(true)
    expect(w.get('[data-testid="runner-launch-compat"]').text()).toContain('单独发起旧兼容方案 1 条')
    expect(w.text()).toContain('与新方案分开发起')
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await flushPromises()
    // 新方案那条发走,旧方案那条留在队列(队列为内存态,不跳批次页)
    expect(w.findAll('[data-testid^="queue-item-"]')).toHaveLength(1)
    expect(toast.warning).toHaveBeenCalledWith(expect.objectContaining({
      message: expect.stringContaining('1 条是旧兼容方案'),
    }))
    expect(launched()).toHaveLength(1)
    // 只剩旧方案 = 不再混批:第二个键收起,主键照常发它
    expect(w.find('[data-testid="runner-launch-compat"]').exists()).toBe(false)
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await flushPromises()
    expect(launched()).toHaveLength(2)
    expect(launched()[1]).toMatchObject({ scenarioId: 'sc-old' })
    expect(w.findAll('[data-testid^="queue-item-"]')).toHaveLength(0)
    w.unmount()
  })
  it('不混批:全是旧兼容方案 → 没有第二个键,主键一次发完且不带配置键;全是新方案 → 照旧带', async () => {
    let w = await mountPicker([{ scenarioId: 'sc-old', legacy: true }, { scenarioId: 'sc-old2', legacy: true }])
    await queued(w, ['sc-old', 'sc-old2'])
    await w.get('[data-testid="runner-exec-config"]').setValue('8')
    await flushPromises()
    expect(w.find('[data-testid="runner-launch-compat"]').exists()).toBe(false)
    expect(w.get('[data-testid="runner-launch"]').text()).toContain('启动可跑的 2 条')
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await flushPromises()
    expect(launched()).toHaveLength(2)
    for (const req of launched()) expect(req).not.toHaveProperty('execConfigId')
    w.unmount()

    vi.mocked(runScenario).mockClear()
    w = await mountPicker([{ scenarioId: 'sc-new', legacy: false }, { scenarioId: 'sc-new2', legacy: false }])
    await queued(w, ['sc-new', 'sc-new2'])
    await w.get('[data-testid="runner-exec-config"]').setValue('8')
    await flushPromises()
    expect(w.find('[data-testid="runner-launch-compat"]').exists()).toBe(false)
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await flushPromises()
    expect(launched()).toHaveLength(2)
    for (const req of launched()) expect(req).toMatchObject({ execConfigId: 8 })
    w.unmount()
  })

  it('队列条:旧兼容方案出「旧兼容」标识并说明按自己的条件运行;新方案不出', async () => {
    const w = await mountPicker([{ scenarioId: 'sc-old', legacy: true }, { scenarioId: 'sc-new', legacy: false }])
    await queued(w, ['sc-old', 'sc-new'])
    expect(w.get('[data-testid="queue-compat-0"]').text()).toBe('旧兼容')
    expect(w.get('[data-testid="queue-compat-0"]').attributes('title')).toContain('按方案自己的条件运行')
    expect(w.find('[data-testid="queue-compat-1"]').exists()).toBe(false)
    w.unmount()
  })

  it('换了方案就按新选的那个算:条上从新方案切到旧兼容方案 → 标识出现、预检不再带配置键', async () => {
    const w = await mountPicker([{ scenarioId: 'sc-1', legacy: false }])
    // 这个场景有两份方案:默认的是新方案,另一份「老的」是旧兼容方案
    vi.mocked(listRunSchemes).mockResolvedValue([FRESH, { ...LEGACY, schemeId: 'legacy', isDefault: false, name: '老的' }] as never)
    await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="queue-compat-0"]').exists()).toBe(false)
    await w.get('[data-testid="runner-exec-config"]').setValue('8')
    await flushPromises()
    expect(lastBodies().at(-1)).toMatchObject({ execConfigId: 8 })
    await w.get('[data-testid="queue-scheme"]').setValue('legacy')
    await flushPromises()
    expect(w.find('[data-testid="queue-compat-0"]').exists()).toBe(true)
    expect(lastBodies().at(-1)).not.toHaveProperty('execConfigId')
    w.unmount()
  })

  const lastWarning = () =>
    (vi.mocked(toast.warning).mock.calls.at(-1)?.[0] as { message?: string } | undefined)?.message ?? ''

  it('主键发走新方案之后:留给单独键的旧兼容方案那条另有说法,不被说成「预检未过」或「可修复后重发」', async () => {
    const w = await mountPicker([{ scenarioId: 'sc-new', legacy: false }, { scenarioId: 'sc-old', legacy: true }])
    await queued(w, ['sc-new', 'sc-old'])
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await flushPromises()
    expect(launched()).toHaveLength(1)
    const msg = lastWarning()
    expect(msg).toContain('另有 1 条是旧兼容方案')
    expect(msg).not.toContain('预检未过')
    expect(msg).not.toContain('可修复后重发')
    expect(msg).not.toContain('还没预检')
    expect(msg).not.toContain('还在预检中')
    w.unmount()
  })

  it('预检未过的旧兼容方案不进单独键:按键只数可跑的旧方案;混批照旧拆开,它按「预检未过」留在队列', async () => {
    const w = await mountPicker([
      { scenarioId: 'sc-new', legacy: false }, { scenarioId: 'sc-old', legacy: true }, { scenarioId: 'sc-old2', legacy: true },
    ])
    vi.mocked(precheckRun).mockImplementation(async ([it]) => [it?.scenarioId === 'sc-old2'
      ? pc(it?.schemeId ?? 'default', { scenarioId: 'sc-old2', schemeValid: false, unboundServices: ['svc-z'] })
      : pc(it?.schemeId ?? 'default', { scenarioId: it?.scenarioId ?? 'sc-1' })])
    await queued(w, ['sc-new', 'sc-old', 'sc-old2'])
    // 可跑的两条:新方案 + 一条旧兼容方案 → 混批;没过的那条不计进「单独发起旧兼容方案 N 条」
    expect(w.get('[data-testid="runner-launch-compat"]').text()).toContain('单独发起旧兼容方案 1 条')
    expect(w.get('[data-testid="runner-launch"]').text()).toContain('启动新方案 1 条')
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await flushPromises()
    expect(launched()).toHaveLength(1)
    expect(launched()[0]).toMatchObject({ scenarioId: 'sc-new' })
    expect(w.findAll('[data-testid^="queue-item-"]')).toHaveLength(2)
    const msg = lastWarning()
    expect(msg).toContain('另有 1 条是旧兼容方案')
    expect(msg).toContain('1 条预检未过')
    // 剩下:可跑的旧兼容方案 + 没过的那条 → 不再混批,单独键收起;主键只发可跑的那条
    expect(w.find('[data-testid="runner-launch-compat"]').exists()).toBe(false)
    await w.get('[data-testid="runner-launch"]').trigger('click')
    await flushPromises()
    expect(launched()).toHaveLength(2)
    expect(launched()[1]).toMatchObject({ scenarioId: 'sc-old' })
    expect(w.findAll('[data-testid^="queue-item-"]')).toHaveLength(1)
    w.unmount()
  })

  it('旧兼容方案那条配置不可用(execConfigError):不说成「选定的那套」也不让靠启动条改选解决 —— 它的预检本来就不带配置键', async () => {
    const w = await mountPicker([{ scenarioId: 'sc-1', legacy: false }])
    // 这个场景有两份方案:默认的是新方案,另一份「老的」是旧兼容方案(同上一条用例)
    vi.mocked(listRunSchemes).mockResolvedValue([FRESH, { ...LEGACY, schemeId: 'legacy', isDefault: false, name: '老的' }] as never)
    await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="runner-exec-config"]').setValue('8')
    await flushPromises()
    // 启动条选着 8 的时候把这条换成旧兼容方案:入参变了 → 重新预检,而入参照样不带配置键
    vi.mocked(precheckRun).mockImplementation(async ([it]) => [pc(it?.schemeId ?? 'default', {
      scenarioId: it?.scenarioId ?? 'sc-1', schemeValid: false, execConfigError: CFG_NOT_FOUND,
    })])
    await w.get('[data-testid="queue-scheme"]').setValue('legacy')
    await flushPromises()
    expect(lastBodies().at(-1)).not.toHaveProperty('execConfigId')
    const err = w.get('[data-testid="runner-exec-config-error"]')
    expect(err.text()).toContain('这条旧兼容方案按自己的条件运行')
    expect(err.text()).toContain('去方案工作台在「兼容区」给它固定一套')
    expect(err.text()).not.toContain('选定的执行配置不可用')
    expect(err.text()).not.toContain('改回「(默认链)」')
    expect(err.text()).not.toContain('显式选一套你有权使用的配置即可')
    w.unmount()
  })
})
