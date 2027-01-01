/**
 * RunConfigPanel 弹层态的预检与执行配置选择(第三步第二片;台账 §3.141)。
 * 直接挂面板(不走 RunDialog 的 Teleport 桩 —— 桩每次重渲都重建面板,结论条
 * 会被重置,数不出调用次数)。核对四件事:
 * - 闸:检查中 / 没完成 / 未过,运行键都不可用,确认也不发;只有「通过」可发;
 * - 同源:预检入参、确认载荷、生效预览三处是同一份执行配置选择;
 * - 去重与次序:改次数 / 并发不重算,改绑定 / 换配置重算;晚到的旧结论不盖
 *   掉新选择;
 * - 未过的去处:原因行 + 链接真的跳得走;方案表旧了有「刷新方案」键,宿主回填
 *   后自动重算。
 *
 * 没开 precheck / execPicker 的面板(执行器右栏内嵌)行为不变,也在这里钉住。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import RunConfigPanel from '@/components/composer/RunConfigPanel.vue'
import type { PrecheckItem, PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import type { ExecConfigRow } from '@/api/execConfigs'
import type { ServiceAliasRow } from '@/api/service-aliases'
import { scenarioSchemesUrl } from '@/utils/links'

const listAllAliasesMock = vi.hoisted(() => vi.fn())
const precheckRunMock = vi.hoisted(() => vi.fn())
const listExecConfigsMock = vi.hoisted(() => vi.fn())
const listProjectExecConfigsMock = vi.hoisted(() => vi.fn())
vi.mock('@/api/service-aliases', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/service-aliases')>()
  return { ...real, listAllAliases: listAllAliasesMock }
})
vi.mock('@/api/scenario-composer', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/scenario-composer')>()
  return { ...real, precheckRun: precheckRunMock }
})
vi.mock('@/api/execConfigs', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/execConfigs')>()
  return {
    ...real, listExecConfigs: listExecConfigsMock, listProjectExecConfigs: listProjectExecConfigsMock,
  }
})
vi.mock('@/api/environments', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/environments')>()
  return { ...real, listEnvironments: vi.fn().mockResolvedValue([]) }
})

const OPTIONS: SchemeV2['options'] =
  { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null }
const DEFAULT_SCHEME: SchemeV2 = {
  schemeId: 'rs-def', name: '默认方案', isDefault: true, revision: 1, schemeUid: 'u-def',
  dataSetSelection: [], injectionEntryIds: [], options: OPTIONS,
}
/** 固定了「压测」这一套(行 2)的自建方案 */
const PINNED: SchemeV2 = {
  schemeId: 'rs-1', name: '冒烟', isDefault: false, revision: 3, schemeUid: 'u-1',
  dataSetSelection: [{ datasetId: 'ds-1' }], injectionEntryIds: [],
  options: OPTIONS,
 
}
const PERSONAL: ExecConfigRow[] = [
  { id: 5, name: '我的 SIT', isDefault: true, revision: 0, systems: [] },
  { id: 6, name: '我的 UAT', isDefault: false, revision: 0, systems: [] },
]
const PROJECT: ExecConfigRow[] = [
  { id: 1, name: '常设', isDefault: true, revision: 0, systems: [] },
  { id: 2, name: '压测', isDefault: false, revision: 0, systems: [] },
]
const aliasRow = (aliasName: string, baseService: string): ServiceAliasRow =>
  ({ aliasName, baseService, slot: null, kind: 'plate', envId: null,
    refMode: 'default', refUsername: null, display: '', createdAt: '', updatedAt: '' })

const pass = (over: Partial<PrecheckResult> = {}): PrecheckResult => ({
  scenarioId: 'sc-1', schemeId: 'rs-1', found: true, schemeFound: true, schemeValid: true,
  deadDatasetIds: [], danglingEntryIds: [], unboundServices: [],
  ...over,
})
/** 一次可控的在途预检:resolve / reject 由用例掌握 */
function deferred<T>() {
  let resolve!: (v: T) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
  return { promise, resolve, reject }
}

type MountOpts = {
  precheck?: boolean
  execPicker?: boolean
  schemes?: SchemeV2[]
  initialSchemeId?: string | null
  initialExecChoice?: string | null
}
function mountPanel(o: MountOpts = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }],
  })
  const push = vi.spyOn(router, 'push').mockResolvedValue(undefined)
  const w = mount(RunConfigPanel, {
    props: {
      footer: true, projectId: 7,
      scenario: { meta: { scenarioId: 'sc-1', name: '场景' }, stepCount: 2 } as never,
      schemes: o.schemes ?? [DEFAULT_SCHEME, PINNED],
      serviceRows: [{ service: 'fin', declaredUrl: null }],
      dataSets: [{ datasetId: 'ds-1', scenarioId: 'sc-1', name: 'DS-1', rowCount: 2, preview: [] }],
      initialSchemeId: o.initialSchemeId ?? null,
      precheck: o.precheck ?? true,
      execPicker: o.execPicker ?? true,
      ...(o.initialExecChoice != null ? { initialExecChoice: o.initialExecChoice } : {}),
    },
    global: { plugins: [router], stubs: { EffectivePreviewDialog: true, QTip: true } },
  })
  return { w, push }
}

const stateText = (w: ReturnType<typeof mount>) => w.get('[data-testid="run-precheck-state"]').text()
const confirmBtn = (w: ReturnType<typeof mount>) => w.get('[data-testid="run-confirm"]')
const lastItem = (): PrecheckItem => precheckRunMock.mock.calls.at(-1)![0][0]
const preview = (w: ReturnType<typeof mount>) => w.findComponent({ name: 'EffectivePreviewDialog' })

beforeEach(() => {
  precheckRunMock.mockReset()
  precheckRunMock.mockResolvedValue([pass()])
  listAllAliasesMock.mockReset()
  listAllAliasesMock.mockResolvedValue([aliasRow('fin', 'fin'), aliasRow('fin-maker', 'fin')])
  listExecConfigsMock.mockReset()
  listExecConfigsMock.mockResolvedValue(PERSONAL)
  listProjectExecConfigsMock.mockReset()
  listProjectExecConfigsMock.mockResolvedValue(PROJECT)
})

describe('RunConfigPanel · 预检闸', () => {
  it('检查中运行键不可用、确认不发;通过后可用,确认发载荷', async () => {
    const d = deferred<PrecheckResult[]>()
    precheckRunMock.mockReturnValueOnce(d.promise)
    const { w } = mountPanel({ initialSchemeId: 'rs-1' })
    expect(precheckRunMock).toHaveBeenCalledTimes(1)
    expect(stateText(w)).toContain('检查中')
    expect(confirmBtn(w).attributes('disabled')).toBeDefined()
    confirmBtn(w).element.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    expect(w.emitted('confirm')).toBeUndefined()

    d.resolve([pass()])
    await flushPromises()
    expect(stateText(w)).toContain('检查通过')
    expect(confirmBtn(w).attributes('disabled')).toBeUndefined()
    await confirmBtn(w).trigger('click')
    const [, opts] = w.emitted('confirm')!.at(-1)!
    expect(opts).toMatchObject({ schemeId: 'rs-1', schemeName: '冒烟' })
  })

  it('预检没应答 → 「没完成」,运行键不可用;点「重新检查」按当前入参重发', async () => {
    precheckRunMock.mockRejectedValueOnce(new Error('network'))
    const { w } = mountPanel()
    await flushPromises()
    expect(stateText(w)).toContain('检查没完成')
    expect(confirmBtn(w).attributes('disabled')).toBeDefined()
    expect(w.find('[data-testid="run-check-error"]').exists()).toBe(false)   // 没有结论,没有原因行

    await w.get('[data-testid="run-precheck-retry"]').trigger('click')
    await flushPromises()
    expect(precheckRunMock).toHaveBeenCalledTimes(2)
    expect(stateText(w)).toContain('检查通过')
  })

  it('预检没完成(checkError:查表失败)→ 「没完成」+ 原因行说不是配置问题', async () => {
    precheckRunMock.mockResolvedValueOnce([pass({
      schemeValid: false, checkError: { code: 'address_lookup_failed', message: '部署地址查表失败' },
    })])
    const { w } = mountPanel()
    await flushPromises()
    expect(stateText(w)).toContain('检查没完成')
    expect(w.get('[data-testid="run-check-error"]').text()).toContain('部署地址查表失败')
    expect(confirmBtn(w).attributes('disabled')).toBeDefined()
  })

  it('没开 precheck(执行器右栏内嵌):没有结论条,预检不发,运行键不受闸', async () => {
    const { w } = mountPanel({ precheck: false, execPicker: false })
    await flushPromises()
    expect(w.find('[data-testid="run-precheck"]').exists()).toBe(false)
    expect(w.find('[data-testid="run-exec-config"]').exists()).toBe(false)
    expect(precheckRunMock).not.toHaveBeenCalled()
    expect(confirmBtn(w).attributes('disabled')).toBeUndefined()
    await confirmBtn(w).trigger('click')
    expect(w.emitted('confirm')).toHaveLength(1)
  })
})

describe('RunConfigPanel · 预检入参、载荷、预览同一份', () => {
  it('入参 = 发起的那一份:方案绑定、凭证来源、方案版本对;切换凭证来源重算', async () => {
    const { w } = mountPanel({ initialSchemeId: 'rs-1' })
    await flushPromises()
    expect(lastItem()).toEqual({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      serviceBindings: {}, credentialSource: 'personal',
      expectedRevision: 3, expectedSchemeUid: 'u-1',
    })

    await w.get('[data-testid="credential-source"]').setValue('project')
    await flushPromises()
    expect(lastItem()).toMatchObject({ credentialSource: 'project' })
    expect(precheckRunMock).toHaveBeenCalledTimes(2)
    await confirmBtn(w).trigger('click')
    expect(w.emitted('confirm')!.at(-1)![1]).toMatchObject({ credentialSource: 'project' })
  })

  it('批 2:方案固定已退役 ——「跟随」项就是普通跟随,不入参两个键;结论条写跟随口径', async () => {
    precheckRunMock.mockResolvedValue([pass({ execConfigSource: 'project_default', execConfigId: 1 })])
    const { w } = mountPanel({ initialSchemeId: 'rs-1' })
    await flushPromises()
    expect(lastItem()).not.toHaveProperty('execConfigId')
    expect(lastItem()).not.toHaveProperty('execConfigMode')
    expect(w.get('[data-testid="run-precheck-config"]').text()).toContain('跟随项目默认')
    expect(w.get('[data-testid="run-exec-config"]').findAll('option')[0].text())
      .toContain('跟随项目默认')
    await confirmBtn(w).trigger('click')
    const opts = w.emitted('confirm')!.at(-1)![1]
    expect(opts).not.toHaveProperty('execConfigId')
    expect(opts).not.toHaveProperty('execConfigMode')
  })

  it('批 2 清理:下拉不再有独立的「跟随项目默认」项;宿主持历史值仍走 execConfigMode(值不改写)', async () => {
    const { w } = mountPanel({ initialSchemeId: 'rs-1', initialExecChoice: 'project_default' })
    await flushPromises()
    // 值是宿主给的(project_default):转换函数仍认(发 execConfigMode),选项
    // 面上没有对应可选项 —— 只剩首项「跟随」
    expect(lastItem()).toMatchObject({ execConfigMode: 'project_default' })
    expect(lastItem()).not.toHaveProperty('execConfigId')
    await confirmBtn(w).trigger('click')
    const opts = w.emitted('confirm')!.at(-1)![1]
    expect(opts).toMatchObject({ execConfigMode: 'project_default' })
    expect(opts).not.toHaveProperty('execConfigId')
    // 选项面:没有可选的 project_default 项(宿主持历史值时只有不可选的占位)
    const opt = w.get('[data-testid="run-exec-config"]').findAll('option')
      .find((o) => o.attributes('value') === 'project_default')
    expect(opt?.attributes('disabled')).toBeDefined()
  })

  it('显式选一套(我的配置):入参、预览、确认三处同一个 execConfigId', async () => {
    const { w } = mountPanel({ initialSchemeId: 'rs-1' })
    await flushPromises()
    await w.get('[data-testid="run-exec-config"]').setValue('6')
    await flushPromises()
    expect(lastItem()).toEqual(expect.objectContaining({ execConfigId: 6 }))
    expect(lastItem()).not.toHaveProperty('execConfigMode')
    expect(preview(w).props('execConfigId')).toBe(6)
    expect(preview(w).props('execConfigMode')).toBeUndefined()
    await confirmBtn(w).trigger('click')
    const opts = w.emitted('confirm')!.at(-1)![1]
    expect(opts).toMatchObject({ execConfigId: 6 })
    expect(opts).not.toHaveProperty('execConfigMode')
  })

  it('默认方案态同样带:选择是执行级的,两条方案路径都生效', async () => {
    const { w } = mountPanel()
    await flushPromises()
    await w.get('[data-testid="run-exec-config"]').setValue('1')
    await flushPromises()
    expect(lastItem()).toEqual(expect.objectContaining({ schemeId: 'rs-def' }))
    await confirmBtn(w).trigger('click')
    expect(w.emitted('confirm')!.at(-1)![1]).toMatchObject({ schemeId: 'rs-def' })
  })

  it('确认的载荷带方案版本对(与预检入参是同一个值);没开预检的面板不带(执行器自己带)', async () => {
    const { w } = mountPanel({ initialSchemeId: 'rs-1' })
    await flushPromises()
    expect(lastItem()).toEqual(expect.objectContaining({ expectedRevision: 3, expectedSchemeUid: 'u-1' }))
    await confirmBtn(w).trigger('click')
    expect(w.emitted('confirm')!.at(-1)![1])
      .toEqual(expect.objectContaining({ schemeId: 'rs-1', expectedRevision: 3, expectedSchemeUid: 'u-1' }))
    w.unmount()

    // 默认方案路径同样带(默认方案也会在别处被改)
    const d = mountPanel()
    await flushPromises()
    expect(lastItem()).toEqual(expect.objectContaining({ schemeId: 'rs-def', expectedRevision: 1, expectedSchemeUid: 'u-def' }))
    await confirmBtn(d.w).trigger('click')
    expect(d.w.emitted('confirm')!.at(-1)![1])
      .toEqual(expect.objectContaining({ schemeId: 'rs-def', expectedRevision: 1, expectedSchemeUid: 'u-def' }))
    d.w.unmount()

    const plain = mountPanel({ precheck: false, execPicker: false, initialSchemeId: 'rs-1' })
    await flushPromises()
    await confirmBtn(plain.w).trigger('click')
    const opts = plain.w.emitted('confirm')!.at(-1)![1]
    expect(opts).not.toHaveProperty('expectedRevision')
    expect(opts).not.toHaveProperty('expectedSchemeUid')
    plain.w.unmount()
  })

  it('方案读面没有版本(旧后端):预检与确认都不带版本对', async () => {
    const { w } = mountPanel({
      initialSchemeId: 'rs-1',
      schemes: [DEFAULT_SCHEME, { ...PINNED, revision: undefined, schemeUid: undefined }],
    })
    await flushPromises()
    expect(lastItem()).not.toHaveProperty('expectedRevision')
    expect(lastItem()).not.toHaveProperty('expectedSchemeUid')
    await confirmBtn(w).trigger('click')
    const opts = w.emitted('confirm')!.at(-1)![1]
    expect(opts).not.toHaveProperty('expectedRevision')
    expect(opts).not.toHaveProperty('expectedSchemeUid')
    w.unmount()
  })

  it('选择不随换方案 chip 重置(与凭证来源同语义)', async () => {
    const { w } = mountPanel()
    await flushPromises()
    await w.get('[data-testid="run-exec-config"]').setValue('6')
    await flushPromises()
    await w.get('[data-testid="scheme-chip-rs-1"]').trigger('click')
    await flushPromises()
    expect((w.get('[data-testid="run-exec-config"]').element as HTMLSelectElement).value).toBe('6')
    expect(lastItem()).toEqual(expect.objectContaining({ schemeId: 'rs-1' }))
  })

  it('结论条点名生效的那一套:项目默认 / 不带配置', async () => {
    precheckRunMock.mockResolvedValue([pass({ execConfigSource: 'project_default', execConfigId: 1 })])
    const { w } = mountPanel()
    await flushPromises()
    expect(w.get('[data-testid="run-precheck-config"]').text()).toContain('执行配置:跟随项目默认 · 常设')
    precheckRunMock.mockResolvedValue([pass({ execConfigSource: null })])
    await w.get('[data-testid="run-precheck-retry"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="run-precheck-config"]').text()).toContain('执行配置:不带执行配置')
  })
})

describe('RunConfigPanel · 发起被后端判「方案对不上」', () => {
  it('版本冲突:旧的「通过」作废,按当前入参重算 → 结论条显示冲突与「刷新方案」,运行键禁用', async () => {
    const { w } = mountPanel({ initialSchemeId: 'rs-1' })
    await flushPromises()
    expect(stateText(w)).toContain('检查通过')
    // 预检通过之后、点发起之前,方案在别处改了:后端核对版本后拒绝发起
    precheckRunMock.mockResolvedValue([pass({
      schemeValid: false,
      contextError: { code: 'scheme_revision_conflict', expectedRevision: 3, currentRevision: 4 },
    })])
    await w.setProps({ lastRunErrorCode: 'scheme_revision_conflict' })
    await flushPromises()
    expect(precheckRunMock).toHaveBeenCalledTimes(2)          // 强制重算(入参没变也重发)
    expect(stateText(w)).toContain('检查未过')
    expect(w.get('[data-testid="run-context-error"]').text()).toContain('方案在别处改过')
    expect(w.find('[data-testid="run-precheck-refresh-schemes"]').exists()).toBe(true)
    expect(confirmBtn(w).attributes('disabled')).toBeDefined()   // 旧的「通过」不再放行
  })

  it('方案已不在 / 待修复同样重算;别的错误码(如超限)不触发', async () => {
    const { w } = mountPanel({ initialSchemeId: 'rs-1' })
    await flushPromises()
    await w.setProps({ lastRunErrorCode: 'too_many_runs' })
    await flushPromises()
    expect(precheckRunMock).toHaveBeenCalledTimes(1)
    precheckRunMock.mockResolvedValue([pass({ schemeValid: false, schemeFound: false })])
    await w.setProps({ lastRunErrorCode: 'scheme_not_owned' })
    await flushPromises()
    expect(precheckRunMock).toHaveBeenCalledTimes(2)
    expect(w.text()).toContain('方案已被删除')
    precheckRunMock.mockResolvedValue([pass({ schemeValid: false, repairBlocked: true })])
    await w.setProps({ lastRunErrorCode: 'scheme_repair_required' })
    await flushPromises()
    expect(precheckRunMock).toHaveBeenCalledTimes(3)
  })
})

describe('RunConfigPanel · 去重与次序', () => {
  it('改次数 / 并发不重算;改绑定才重算', async () => {
    const { w } = mountPanel()
    await flushPromises()
    expect(precheckRunMock).toHaveBeenCalledTimes(1)
    await w.get('[data-testid="n-runs"]').setValue('3')
    await w.get('[data-testid="parallel"]').setValue('2')
    await flushPromises()
    expect(precheckRunMock).toHaveBeenCalledTimes(1)
    await w.get('[data-testid="binding-alias"]').setValue('fin-maker')
    await flushPromises()
    expect(precheckRunMock).toHaveBeenCalledTimes(2)
    expect(lastItem()).toEqual(expect.objectContaining({ serviceBindings: { fin: { alias: 'fin-maker' } } }))
  })

  it('晚到的旧结论不盖掉新选择', async () => {
    const slow = deferred<PrecheckResult[]>()
    precheckRunMock.mockReturnValueOnce(slow.promise)
    const { w } = mountPanel()
    await w.get('[data-testid="scheme-chip-rs-1"]').trigger('click')
    await flushPromises()                                   // 第二次(新选择)已回:通过
    expect(precheckRunMock).toHaveBeenCalledTimes(2)
    expect(stateText(w)).toContain('检查通过')

    slow.resolve([pass({ schemeValid: false, unboundServices: ['fin'] })])
    await flushPromises()
    expect(stateText(w)).toContain('检查通过')
    expect(w.find('[data-testid="runner-unbound"]').exists()).toBe(false)
  })
})

describe('RunConfigPanel · 未过的去处', () => {
  it('上下文不可用(组合缺失):原因行 + 链接跳方案工作台;确认不发', async () => {
    precheckRunMock.mockResolvedValue([pass({
      schemeValid: false, contextError: { code: 'identity_combo_missing', comboId: 4 },
    })])
    const { w, push } = mountPanel({ initialSchemeId: 'rs-1' })
    await flushPromises()
    expect(stateText(w)).toContain('检查未过')
    const line = w.get('[data-testid="run-context-error"]')
    expect(line.text()).toContain('账户组合已不存在')
    // 去处另开标签页(第三十一轮评审整改):运行弹窗带着一次性交接与临时调整,
    // 同页跳走就随组件卸载丢了 —— 此前弹窗宿主里 router.push
    const open = vi.spyOn(window, 'open').mockReturnValue(null)
    try {
      await line.get('a').trigger('click')
      // 断言放在还原之前:mockRestore 会连同记录一起清掉
      expect(open).toHaveBeenCalledWith(scenarioSchemesUrl('sc-1'), '_blank', 'noopener')
      expect(push).not.toHaveBeenCalled()
    } finally {
      open.mockRestore()
    }
    expect(confirmBtn(w).attributes('disabled')).toBeDefined()
    confirmBtn(w).element.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    expect(w.emitted('confirm')).toBeUndefined()
  })

  it('批 2 后没有「方案固定」:配置不可用走「项目默认」专用行,出处说「显式选一套」(方案固定行随 0086 退役)', async () => {
    precheckRunMock.mockResolvedValue([pass({
      schemeValid: false,
      execConfigError: { code: 'exec_config_not_found', message: '执行配置不可用(已不存在,或当前执行人无权使用)' },
    })])
    const { w } = mountPanel({ initialSchemeId: 'rs-1' })
    await flushPromises()
    const text = w.get('[data-testid="run-exec-config-error"]').text()
    // 跟随项目默认 → 报「项目默认执行配置不可用」,去处 = 显式选一套
    expect(text).toContain('项目默认执行配置不可用')
    expect(text).toContain('显式选一套')
    expect(stateText(w)).toContain('检查未过')
  })

  it('地址未落点:阻断行,默认方案态指面板里的「用户与服务」', async () => {
    precheckRunMock.mockResolvedValue([pass({ schemeValid: false, unboundServices: ['fin'] })])
    const { w } = mountPanel()
    await flushPromises()
    const line = w.get('[data-testid="runner-unbound"]')
    expect(line.text()).toContain('地址未落点')
    expect(line.text()).toContain('在「用户与服务」给服务选一个身份条目')
    expect(stateText(w)).toContain('检查未过')
  })

  it('默认方案态的临时换绑:回填的新表里默认方案的绑定没变就留着,变了才按新原值重置', async () => {
    // 候选是同基别名(服务键本身不列),给两个可选的
    listAllAliasesMock.mockResolvedValue([aliasRow('fin-maker', 'fin'), aliasRow('fin-qa', 'fin')])
    const { w } = mountPanel()
    await flushPromises()
    const binding = () => (w.get('[data-testid="binding-alias"]').element as HTMLSelectElement).value
    expect(binding()).toBe('')                              // 默认方案没带绑定
    await w.get('[data-testid="binding-alias"]').setValue('fin-maker')
    expect(binding()).toBe('fin-maker')
    // 宿主重取方案表(另存为方案之后 / 「刷新方案」):整表换新引用,默认方案只是修订前进
    await w.setProps({ schemes: [{ ...DEFAULT_SCHEME, revision: 2, options: { ...OPTIONS, n_runs: 3 } }, { ...PINNED }] })
    await flushPromises()
    expect(binding()).toBe('fin-maker')                    // 用户叠在上面的换绑还在
    // 批 2(006):方案不再自带绑定 —— 修订前进只重置数据面,右栏临时换绑仍保留
    await w.setProps({
      schemes: [{ ...DEFAULT_SCHEME, revision: 3 }, { ...PINNED }],
    })
    await flushPromises()
    expect(binding()).toBe('fin-maker')
  })

  it('方案版本不一致:出「刷新方案」键;宿主回填新表后自动重算、键收起', async () => {
    precheckRunMock.mockResolvedValueOnce([pass({
      schemeValid: false,
      contextError: { code: 'scheme_revision_conflict', expectedRevision: 3, currentRevision: 4 },
    })])
    const { w } = mountPanel({ initialSchemeId: 'rs-1' })
    await flushPromises()
    expect(w.get('[data-testid="run-context-error"]').text()).toContain('方案在别处改过')
    expect(w.get('[data-testid="run-context-error"]').text()).toContain('第 3 版,现在是第 4 版')
    expect(w.get('[data-testid="run-precheck-refresh-schemes"]').text()).toBe('刷新方案')
    await w.get('[data-testid="run-precheck-refresh-schemes"]').trigger('click')
    expect(w.emitted('refreshSchemes')).toHaveLength(1)
    expect(w.find('[data-testid="run-precheck-refresh-schemes"]').exists()).toBe(true)   // 回填前还留着

    // 宿主重取回填:同一个方案、修订前进
    precheckRunMock.mockResolvedValue([pass()])
    await w.setProps({ schemes: [DEFAULT_SCHEME, { ...PINNED, revision: 4 }] })
    await flushPromises()
    expect(precheckRunMock).toHaveBeenCalledTimes(2)
    expect(lastItem()).toEqual(expect.objectContaining({ expectedRevision: 4 }))
    expect(stateText(w)).toContain('检查通过')
    expect(w.find('[data-testid="run-precheck-refresh-schemes"]').exists()).toBe(false)
  })

  it('方案已被删:结论行说明 + 「刷新方案」键;回填后回默认方案', async () => {
    precheckRunMock.mockResolvedValueOnce([pass({ schemeValid: false, schemeFound: false })])
    const { w } = mountPanel({ initialSchemeId: 'rs-1' })
    await flushPromises()
    expect(w.text()).toContain('方案已被删除')
    expect(w.text()).toContain('点「刷新方案」重取方案表')
    expect(w.find('[data-testid="run-precheck-refresh-schemes"]').exists()).toBe(true)
    await w.setProps({ schemes: [DEFAULT_SCHEME] })
    await flushPromises()
    expect(lastItem()).toEqual(expect.objectContaining({ schemeId: 'rs-def' }))
    expect(stateText(w)).toContain('检查通过')
  })
})

/** 动线评审高#1(2026-12-31):实际环境上屏 —— precheck.envContext 回包
 *  已有、修前只在混拼报错时可见;现在结论条直接点名。 */
describe('RunConfigPanel · 结论条显示实际环境(envContext)', () => {
  it('回包带 envContext:结论条出「实际环境:#id(source)」;没有则不出(不猜)', async () => {
    precheckRunMock.mockResolvedValue([pass({
      envContext: { environmentId: 3, environmentSource: 'project' },
    })])
    const { w } = mountPanel()
    await flushPromises()
    expect(w.get('[data-testid="run-precheck-env"]').text())
      .toContain('实际环境:#3(project)')
    precheckRunMock.mockResolvedValue([pass({ envContext: null })])
    await w.get('[data-testid="run-precheck-retry"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="run-precheck-env"]').exists()).toBe(false)
    w.unmount()
  })
})
