/**
 * RunConfigPanel 右栏内嵌态(footer=false)与宿主之间的状态契约 ——
 * 2026-12-15 评审 P1-01 的修法:
 * - 队列条持有运行配置,面板是它的编辑器:挂载时不发 change(没动过就没有
 *   「已存配置」);之后任何输入变化都发 change,载荷与 confirm 同构;
 * - initialOpts 回填这条已存的配置(凭证来源 / 参数 / 绑定 / 调试);
 * - initialSchemeId 是宿主驱动的方案切换(执行器卡片上的方案下拉),chip 跟随;
 * - 凭证来源是执行级的选择,自建方案下也要能切(此前只在默认方案分支里);
 * - 弹层壳(footer=true)不发 change:它只在点确认时拿载荷,行为不变。
 * - 2026-12-16 第三轮评审 P1-01:change 载荷是**完整的编辑状态** —— 默认
 *   方案态恒带绑定 / 停止步骤 / 次数 / 并发,空绑定、全部步骤、1 次、1 并发
 *   也是取值;initialOpts 按键回填(存了哪个键就用哪个键的值)。省略缺省
 *   字段只在拼 API 请求的那一步(buildRunRequest)。
 *
 * 两个真实组件之间的联动在 views/__tests__/Runner.panel-sync.test.ts。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import RunConfigPanel from '@/components/composer/RunConfigPanel.vue'
import type { DataSetSelection, SchemeV2 } from '@/api/scenario-composer'
import type { RunConfirmOpts } from '@/composables/useRunAssembly'
import type { ServiceAliasRow } from '@/api/service-aliases'

const listAllAliasesMock = vi.hoisted(() => vi.fn())
vi.mock('@/api/service-aliases', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/service-aliases')>()
  return { ...real, listAllAliases: listAllAliasesMock }
})

const aliasRow = (aliasName: string, baseService: string): ServiceAliasRow =>
  ({ aliasName, baseService, slot: null, kind: 'plate', envId: null,
    refMode: 'default', refUsername: null, display: '', createdAt: '', updatedAt: '' })

const DEFAULT_SCHEME: SchemeV2 = {
  schemeId: 'rs-def', name: '默认方案', isDefault: true,
  dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
  options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
}
const CUSTOM_SCHEME: SchemeV2 = {
  schemeId: 'rs-1', name: '冒烟', isDefault: false,
  dataSetSelection: [{ datasetId: 'ds-1' }], injectionEntryIds: [],
  serviceBindings: { fin: { alias: 'fin-maker' } },
  options: { step_from: null, step_to: 1, n_runs: 2, parallel: 1, subscribe: null },
}

type MountOpts = {
  footer?: boolean
  projectId?: number | null
  initialOpts?: RunConfirmOpts | null
  initialSchemeId?: string | null
  schemes?: SchemeV2[]
  /** 场景步数(停于步骤下拉的选项数);不给 = 0,下拉只有「运行全部步骤」 */
  stepCount?: number
}
function mountPanel(o: MountOpts = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { template: '<div/>' } }],
  })
  return mount(RunConfigPanel, {
    props: {
      footer: o.footer ?? false,
      schemes: o.schemes ?? [DEFAULT_SCHEME, CUSTOM_SCHEME],
      serviceRows: [{ service: 'fin', declaredUrl: null }],
      projectId: o.projectId ?? 7,
      initialOpts: o.initialOpts ?? null,
      initialSchemeId: o.initialSchemeId ?? null,
      ...(o.stepCount
        ? { scenario: { meta: { scenarioId: 'sc-1', name: '场景' }, stepCount: o.stepCount } as never }
        : {}),
    },
    global: {
      plugins: [router],
      stubs: { EffectivePreviewDialog: true, QTip: true },
    },
  })
}

type Payload = { selection: DataSetSelection[]; opts: RunConfirmOpts }
function changes(w: ReturnType<typeof mountPanel>): Payload[] {
  const ev = w.emitted('change') as Array<[DataSetSelection[], RunConfirmOpts]> | undefined
  return (ev ?? []).map(([selection, opts]) => ({ selection, opts }))
}
const last = (w: ReturnType<typeof mountPanel>): RunConfirmOpts =>
  changes(w).at(-1)!.opts

describe('RunConfigPanel 右栏内嵌:改动即发 change', () => {
  beforeEach(() => {
    listAllAliasesMock.mockReset().mockResolvedValue([aliasRow('fin', 'fin'), aliasRow('fin-maker', 'fin')])
  })

  it('挂载不发;改凭证来源 → change 带 credentialSource,其余是方案原值(完整状态)', async () => {
    const w = mountPanel()
    await flushPromises()
    expect(w.emitted('change')).toBeUndefined()

    await w.get('[data-testid="credential-source"]').setValue('project')
    expect(changes(w)).toHaveLength(1)
    // 方案原值也显式带着(空绑定 / 全部步骤 / 1 次 / 1 并发是取值)
    expect(last(w)).toEqual({
      schemeId: 'rs-def', schemeName: '默认方案',
      serviceBindings: {}, stepTo: null, nRuns: 1, parallel: 1,
      credentialSource: 'project',
    })
    w.unmount()
  })

  it('弹层壳(footer=true)同样操作不发 change —— 只在确认时拿载荷', async () => {
    const w = mountPanel({ footer: true })
    await flushPromises()
    await w.get('[data-testid="credential-source"]').setValue('project')
    await w.get('[data-testid="n-runs"]').setValue(3)
    expect(w.emitted('change')).toBeUndefined()
    await w.get('[data-testid="run-confirm"]').trigger('click')
    expect(w.emitted('confirm')).toHaveLength(1)
    w.unmount()
  })

  it('参数按后端上限钳位后发出(0 → 1;999 → 64)', async () => {
    const w = mountPanel()
    await flushPromises()
    await w.get('[data-testid="n-runs"]').setValue(999)
    expect(last(w).nRuns).toBe(64)
    await w.get('[data-testid="n-runs"]').setValue(0)
    expect(last(w).nRuns).toBe(1)
    w.unmount()
  })

  it('自建方案下也有凭证来源选择器;切项目凭证 → change = 方案原值 + credentialSource', async () => {
    const w = mountPanel({ initialSchemeId: 'rs-1' })
    await flushPromises()
    const sel = w.find('[data-testid="credential-source"]')
    expect(sel.exists()).toBe(true)
    await sel.setValue('project')
    expect(last(w)).toEqual({
      schemeId: 'rs-1', schemeName: '冒烟',
      stepTo: 1, nRuns: 2,
      serviceBindings: { fin: { alias: 'fin-maker' } },
      credentialSource: 'project',
    })
    expect(changes(w).at(-1)!.selection).toEqual([{ datasetId: 'ds-1' }])
    w.unmount()
  })
})

describe('RunConfigPanel 右栏内嵌:从宿主回填(initialSchemeId / initialOpts)', () => {
  beforeEach(() => {
    listAllAliasesMock.mockReset().mockResolvedValue([aliasRow('fin', 'fin'), aliasRow('fin-maker', 'fin')])
  })

  it('initialSchemeId = 队列条当前的方案:挂载即选中;宿主换方案 → chip 跟随,不在列表的值忽略', async () => {
    const w = mountPanel({ initialSchemeId: 'rs-1' })
    await flushPromises()
    expect(w.get('[data-testid="scheme-chip-rs-1"]').classes()).toContain('active')
    // 宿主驱动(执行器卡片上的方案下拉):预选值变了 → chip 跟着走
    await w.setProps({ initialSchemeId: 'rs-def' })
    expect(w.get('[data-testid="scheme-chip-rs-def"]').classes()).toContain('active')
    await w.setProps({ initialSchemeId: 'rs-gone' })
    expect(w.get('[data-testid="scheme-chip-rs-def"]').classes()).toContain('active')
    w.unmount()
  })

  it('initialOpts 回填已存配置:凭证来源 / 参数 / 绑定 / 调试;之后任何改动发出的载荷都带着它们', async () => {
    const w = mountPanel({
      initialOpts: {
        schemeId: 'rs-def', schemeName: '默认方案', credentialSource: 'project',
        nRuns: 3, parallel: 2, stepTo: 1,
        serviceBindings: { fin: { alias: 'fin-maker' } },
        debug: { pause: 'every_step', breakpoints: ['step-001:call_before'] },
      },
    })
    await flushPromises()
    // 注:nRuns=3 时调试不进载荷(引擎约束调试只在单 case)
    expect((w.get('[data-testid="credential-source"]').element as HTMLSelectElement).value).toBe('project')
    expect((w.get('[data-testid="n-runs"]').element as HTMLInputElement).value).toBe('3')
    expect((w.get('[data-testid="parallel"]').element as HTMLInputElement).value).toBe('2')
    expect((w.get('[data-testid="binding-alias"]').element as HTMLSelectElement).value).toBe('fin-maker')
    expect((w.get('[data-testid="debug-breakpoints"]').element as HTMLInputElement).value)
      .toBe('step-001:call_before')

    await w.get('[data-testid="n-runs"]').setValue(1)
    expect(last(w)).toEqual({
      schemeId: 'rs-def', schemeName: '默认方案', credentialSource: 'project',
      stepTo: 1, nRuns: 1, parallel: 2,
      serviceBindings: { fin: { alias: 'fin-maker' } },
      debug: { pause: 'every_step', breakpoints: ['step-001:call_before'] },
    })
    w.unmount()
  })

  it('没给 initialOpts:一切从方案原值起步(凭证来源 = 个人)', async () => {
    const w = mountPanel()
    await flushPromises()
    expect((w.get('[data-testid="credential-source"]').element as HTMLSelectElement).value).toBe('personal')
    expect((w.get('[data-testid="binding-alias"]').element as HTMLSelectElement).value).toBe('')
    w.unmount()
  })
})

// ── 2026-12-16 第三轮评审 P1-01:载荷是完整的编辑状态 ──────────────
// 默认方案自带配置时,「清空」也是取值:空绑定、全部步骤、1 次、1 并发。
// 此前载荷按「与缺省不同才带」拼,清空后发出的是 { schemeId, schemeName };
// 宿主存下它,切走再切回时面板按键非空才回填 —— 这些键被方案原值顶回,
// 右栏显示方案原值,发起用的却是清空后的值;再改任意一项,被顶回的值
// 就随 change 写回去,清空的结果静默丢失。
describe('RunConfigPanel 右栏内嵌:完整编辑状态(2026-12-16 第三轮评审 P1-01)', () => {
  /** 默认方案自带配置:一个绑定、停于第 2 步后、2 次 × 3 并发 */
  const OWN_SCHEME: SchemeV2 = {
    ...DEFAULT_SCHEME,
    serviceBindings: { fin: { alias: 'fin-maker' } },
    options: { step_from: null, step_to: 1, n_runs: 2, parallel: 3, subscribe: null },
  }
  const CLEARED: RunConfirmOpts = {
    schemeId: 'rs-def', schemeName: '默认方案',
    serviceBindings: {}, stepTo: null, nRuns: 1, parallel: 1,
  }
  const val = (w: ReturnType<typeof mountPanel>, id: string): string =>
    ((w.get(`[data-testid="${id}"]`).element) as HTMLInputElement | HTMLSelectElement).value
  /** 按序号选下拉项再触发 change。「运行全部步骤」那项的值是 null,jsdom 里
   *  它的 DOM value 不是空串,setValue('') 选不中,只能按序号来 */
  async function pickIndex(w: ReturnType<typeof mountPanel>, id: string, idx: number): Promise<void> {
    const sel = w.get(`[data-testid="${id}"]`)
    ;(sel.element as HTMLSelectElement).selectedIndex = idx
    await sel.trigger('change')
  }

  beforeEach(() => {
    listAllAliasesMock.mockReset().mockResolvedValue([aliasRow('fin', 'fin'), aliasRow('fin-maker', 'fin')])
  })

  it('清空默认方案自带的配置 → change 显式带空绑定 / 全部步骤 / 1 次 / 1 并发', async () => {
    const w = mountPanel({ schemes: [OWN_SCHEME, CUSTOM_SCHEME], stepCount: 2 })
    await flushPromises()
    expect(val(w, 'binding-alias')).toBe('fin-maker')       // 方案原值起步
    expect(val(w, 'n-runs')).toBe('2')
    await w.get('[data-testid="binding-alias"]').setValue('')
    await pickIndex(w, 'step-to', 0)                     // 运行全部步骤
    await w.get('[data-testid="n-runs"]').setValue(1)
    await w.get('[data-testid="parallel"]').setValue(1)
    expect(last(w)).toEqual(CLEARED)
    w.unmount()
  })

  it('initialOpts 按键回填:清空后的值不被方案原值顶回;之后改一处,发出的是「清空 + 这一处」', async () => {
    const w = mountPanel({ schemes: [OWN_SCHEME, CUSTOM_SCHEME], stepCount: 2, initialOpts: CLEARED })
    await flushPromises()
    expect(val(w, 'binding-alias')).toBe('')
    expect((w.get('[data-testid="step-to"]').element as HTMLSelectElement).selectedIndex).toBe(0)
    expect(val(w, 'n-runs')).toBe('1')
    expect(val(w, 'parallel')).toBe('1')
    expect(w.emitted('change')).toBeUndefined()               // 回填不算改动
    await w.get('[data-testid="n-runs"]').setValue(3)
    expect(last(w)).toEqual({ ...CLEARED, nRuns: 3 })
    w.unmount()
  })

  it('initialOpts 不带某个键(宿主没存这一项)→ 这一项仍从方案原值起步', async () => {
    // 只带凭证来源的形态(动过右栏之前就选了项目凭证的条目):四个键都没有
    const w = mountPanel({
      schemes: [OWN_SCHEME, CUSTOM_SCHEME], stepCount: 2,
      initialOpts: { schemeId: 'rs-def', schemeName: '默认方案', credentialSource: 'project' },
    })
    await flushPromises()
    expect(val(w, 'credential-source')).toBe('project')
    expect(val(w, 'binding-alias')).toBe('fin-maker')
    expect((w.get('[data-testid="step-to"]').element as HTMLSelectElement).selectedIndex).toBe(2)
    expect(val(w, 'n-runs')).toBe('2')
    expect(val(w, 'parallel')).toBe('3')
    w.unmount()
  })
})

/** 输入框当前显示的文本(按 test id) */
const shown = (w: ReturnType<typeof mountPanel>, id: string): string =>
  (w.get(`[data-testid="${id}"]`).element as HTMLInputElement).value

describe('RunConfigPanel · 超限的次数 / 并发度:输入框显示的就是会发出的值(台账 §3.103 ②)', () => {
  beforeEach(() => {
    listAllAliasesMock.mockReset().mockResolvedValue([aliasRow('fin', 'fin'), aliasRow('fin-maker', 'fin')])
  })

  it('内嵌态:填 65 → 载荷按上限是 64;失焦后输入框也写回 64(此前显示 65、发出 64)', async () => {
    const w = mountPanel()
    await flushPromises()
    await w.get('[data-testid="n-runs"]').setValue(65)
    await w.get('[data-testid="parallel"]').setValue(65)
    expect(last(w).nRuns).toBe(64)
    expect(last(w).parallel).toBe(64)
    // 只动了值、还没失焦:输入框还是用户填的
    expect(shown(w, 'n-runs')).toBe('65')

    // 任一框失焦,两个框一起写回
    await w.get('[data-testid="n-runs"]').trigger('blur')
    expect(shown(w, 'n-runs')).toBe('64')
    expect(shown(w, 'parallel')).toBe('64')
    // 写回不改变载荷(载荷本来就一直按钳位算)
    expect(last(w)).toMatchObject({ nRuns: 64, parallel: 64 })
    w.unmount()
  })

  it('弹层壳:同样在失焦时写回,摘要 chips 与确认载荷同值', async () => {
    const w = mountPanel({ footer: true })
    await flushPromises()
    await w.get('[data-testid="n-runs"]').setValue(65)
    await w.get('[data-testid="n-runs"]').trigger('blur')
    await flushPromises()
    expect(shown(w, 'n-runs')).toBe('64')
    expect(w.get('.run-summary').text()).toContain('基线 ×64')
    await w.get('[data-testid="run-confirm"]').trigger('click')
    const opts = w.emitted('confirm')?.[0]?.[1] as RunConfirmOpts
    expect(opts.nRuns).toBe(64)
    w.unmount()
  })

  it('清空或填 0:失焦回到下限 1;小数向下取整', async () => {
    const w = mountPanel()
    await flushPromises()
    await w.get('[data-testid="n-runs"]').setValue('')
    await w.get('[data-testid="n-runs"]').trigger('blur')
    expect(shown(w, 'n-runs')).toBe('1')
    await w.get('[data-testid="parallel"]').setValue(0)
    await w.get('[data-testid="parallel"]').trigger('blur')
    expect(shown(w, 'parallel')).toBe('1')
    await w.get('[data-testid="n-runs"]').setValue(3.7)
    await w.get('[data-testid="n-runs"]').trigger('blur')
    expect(shown(w, 'n-runs')).toBe('3')
    w.unmount()
  })
})

// ── 2026-12-16 第四份评审 P1-02:生效预览对默认方案也带方案号 ──────────
// 后端允许默认方案绑账户组合,预检与派发按 schemeId 读方案、取组合;预览
// 此前收不到默认方案的 schemeId(这里对默认方案传 undefined),同一个方案
// 三个入口给出不同的身份。绑定随载荷那一份送出(清空的行不送),与派发
// 同一条规则:请求带了就只认请求。
describe('RunConfigPanel · 生效预览:默认方案也带方案号,绑定与发起载荷同源', () => {
  /** 默认方案自带一个绑定 */
  const OWN: SchemeV2 = {
    ...DEFAULT_SCHEME,
    serviceBindings: { fin: { alias: 'fin-maker' } },
  }
  const previewOf = (w: ReturnType<typeof mountPanel>) =>
    w.findComponent({ name: 'EffectivePreviewDialog' }).props()

  beforeEach(() => {
    listAllAliasesMock.mockReset().mockResolvedValue([aliasRow('fin', 'fin'), aliasRow('fin-maker', 'fin')])
  })

  it('默认方案:预览带 schemeId(此前是 undefined),绑定 = 会随发起下发的那一份', async () => {
    const w = mountPanel({ schemes: [OWN, CUSTOM_SCHEME], stepCount: 2 })
    await flushPromises()
    expect(previewOf(w).schemeId).toBe('rs-def')
    expect(previewOf(w).serviceBindings).toEqual({ fin: { alias: 'fin-maker' } })

    // 清空绑定:预览送出的也是「不带」—— 后端不会把方案原值合并回来
    await w.get('[data-testid="binding-alias"]').setValue('')
    expect(previewOf(w).serviceBindings).toEqual({})
    expect(last(w).serviceBindings).toEqual({})             // 与发起载荷同一份
    w.unmount()
  })

  it('自建方案:照旧带 schemeId 与方案自己的绑定', async () => {
    const w = mountPanel({ schemes: [OWN, CUSTOM_SCHEME], initialSchemeId: 'rs-1', stepCount: 2 })
    await flushPromises()
    expect(previewOf(w).schemeId).toBe('rs-1')
    expect(previewOf(w).serviceBindings).toEqual({ fin: { alias: 'fin-maker' } })
    w.unmount()
  })
})
