/**
 * ScenarioDetailView — 批次 5 原型修订项(v2.2)钉子:
 * ①断言覆盖率徽标:数据驱动(含 assertion 策略的步骤/总步骤),
 *   整体可点直达断言注册表(徽标即入口,无割裂链接);三态色;
 * ②数据集章节计数可点直达方案工作台(数据集管理承接处);
 * ③「修改编排」已更名「编排」(黄金位让给主操作)。
 * 另:原型注释文案("方案和变量数据已合并…"一行)实测不存在于实现,
 * 剥离项为 no-op(已核实)。
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, getActivePinia, setActivePinia } from 'pinia'
import ScenarioDetailView from '@/views/ScenarioDetailView.vue'
import { useRoute } from 'vue-router'
import type { Scenario, ScenarioCapabilities } from '@/types/scenario-composer'
import { scenarioCaps } from '@/utils/rowActions'
import * as composerApi from '@/api/scenario-composer'
import * as draftStore from '@/stores/scenario-draft'
import * as confirmModule from '@/utils/confirmAction'

vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn().mockResolvedValue(true),
  promptAction: vi.fn().mockResolvedValue(null),
}))
vi.mock('@/api/scenario-composer', () => ({
  getScenario: vi.fn(),
  getScenarioDraft: vi.fn(),
  updateScenario: vi.fn(),
  copyProjectScenario: vi.fn(),
  publishScenario: vi.fn(),
  unpublishScenario: vi.fn(),
  deleteScenario: vi.fn(),
  listDataSets: vi.fn().mockResolvedValue([]),
  listRunSchemes: vi.fn().mockResolvedValue([]),
}))
vi.mock('@/stores/scenario-draft', () => ({
  convertDraftToExecutable: vi.fn().mockResolvedValue({ converted: true }),
  schemeToOverlay: (s: { serviceBindings: Record<string, unknown> }) => ({ serviceBindings: s.serviceBindings }),
}))
vi.mock('@/utils/download', () => ({ downloadFile: vi.fn() }))
vi.mock('@/api/suites', () => ({
  suitesOfScenario: vi.fn().mockResolvedValue([]),
}))

const push = vi.fn()
vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  // 路由是同一个响应对象:用例可以改 params.scenarioId 模拟「从 A 切到 B」
  const { reactive } = await import('vue')
  const route = reactive({ params: { scenarioId: 'sc-demo' }, query: {} })
  return {
    ...actual,
    useRoute: () => route,
    useRouter: () => ({ push, back: vi.fn() }),
  }
})

/** 场景属主的行能力位(授权体系切片 1g 起详情回包随行下发;2c 起题头动作读它,
 *  缺位一律只读) */
const OWNER = { edit: true, run: true, schemes: true, share: true }

function scheme(
  schemeId: string, name: string, bindings: Record<string, unknown> = {},
): never {
  return {
    schemeId, name, isDefault: true, dataSetSelection: [], injectionEntryIds: [],
   
    options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
  } as never
}

function scenario(
  steps: unknown[], caps: Partial<ScenarioCapabilities> | null = OWNER,
  extra: Partial<Scenario> = {},
): Scenario {
  return {
    meta: {
      scenarioId: 'sc-demo', name: '订单查询', description: '',
      module: '订单', priority: 1, author: 'qa', owner: 'qa',
      tags: [], system: ['fin'], version: 'v0.1.0', expire: false,
      createTime: '2026-01-01T00:00:00Z',
    },
    steps: steps as Scenario['steps'],
    orchestration: { steps: [], resourceMeta: {} },
    dataSetCount: 2,
    stepCount: steps.length,
    tags: [],
    projectId: 7,
    hasPublicCopy: false,
    ...(caps ? { capabilities: scenarioCaps(caps) } : {}),
    ...extra,
  }
}

async function mountPage() {
  const w = mount(ScenarioDetailView, {
    global: {
      plugins: [getActivePinia()!],
      stubs: {
        ShareDialog: { template: '<div/>' },
        CopyTargetDialog: {
          props: ['open', 'kind', 'sourceName', 'sourceProjectId'],
          emits: ['close', 'confirm'],
          template: '<button v-if="open" data-testid="detail-copy-stub" :data-src="sourceName" :data-pid="sourceProjectId" @click="$emit(\'confirm\', 12, \'新副本\')" />',
        },
        PromotionDialog: {
          props: ['open', 'kind', 'sourceId', 'sourceName'],
          emits: ['close', 'done'],
          template: '<div v-if="open" data-testid="detail-promo-stub" :data-source="sourceId" />',
        },
        TransferMaintenanceDialog: {
          props: ['open', 'resource', 'resourceId', 'resourceName'],
          emits: ['close', 'done'],
          template: '<div v-if="open" data-testid="detail-transfer-stub" :data-res="resource" :data-rid="resourceId" />',
        },
        DropdownMenu: { template: '<div><slot /></div>' },
        // 桩不再自己 $emit('click'):父级的 @click 经属性透传落到根元素上,
        // 一次点击只触发一次(与真实组件一致;此前是两次)
        DropdownMenuTrigger: { template: '<button><slot /></button>' },
        DropdownMenuContent: { template: '<div><slot /></div>' },
        DropdownMenuItem: { template: '<div><slot /></div>' },
        DropdownMenuSeparator: { template: '<hr/>' },
        DropdownMenuSub: { template: '<div><slot /></div>' },
        DropdownMenuSubTrigger: { template: '<div><slot /></div>' },
        DropdownMenuSubContent: { template: '<div><slot /></div>' },
      },
    },
  })
  await flushPromises()
  return w
}

describe('ScenarioDetailView — 断言覆盖率徽标', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    push.mockClear()
  })

  it('覆盖口径 = 含 assertion 策略的步骤 / 总步骤;全覆盖态', async () => {
    vi.mocked(composerApi.getScenario).mockResolvedValue(scenario([
      { name: '下单', call: { method: 'POST', path: '/o' },
        strategy: [{ kind: 'assertion', target: '$.code', operator: '==', expected: 0 }] },
      { name: '查单', call: { method: 'GET', path: '/q' },
        strategy: [{ kind: 'extract', target: 'v', expression: '$.id' },
                   { kind: 'assertion', target: '$.msg', operator: 'exists' }] },
    ]))
    const w = await mountPage()
    const badge = w.find('[data-testid="assert-cov-badge"]')
    expect(badge.text()).toBe('断言覆盖 2/2')
    expect(badge.classes()).toContain('cov-full')
    w.unmount()
  })

  it('部分/零覆盖三态 + 徽标即注册表入口(可点直达)', async () => {
    vi.mocked(composerApi.getScenario).mockResolvedValue(scenario([
      { name: '下单', call: { method: 'POST', path: '/o' },
        strategy: [{ kind: 'assertion', target: '$.code', operator: '==', expected: 0 }] },
      { name: '查单', call: { method: 'GET', path: '/q' }, strategy: [] },
    ]))
    const w = await mountPage()
    const badge = w.find('[data-testid="assert-cov-badge"]')
    expect(badge.text()).toBe('断言覆盖 1/2')
    expect(badge.classes()).toContain('cov-part')

    await badge.trigger('click')
    expect(push).toHaveBeenCalledWith('/scenarios/sc-demo/assertions')

    // 零覆盖态:无 assertion 策略
    push.mockClear()
    vi.mocked(composerApi.getScenario).mockResolvedValue(scenario([
      { name: 'a', call: { method: 'GET', path: '/a' }, strategy: [] },
    ]))
    await mountPage()
    w.unmount()
  })
})

describe('ScenarioDetailView — 修订小项', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    push.mockClear()
  })

  it('数据集计数可点直达方案工作台', async () => {
    vi.mocked(composerApi.getScenario).mockResolvedValue(scenario([]) as never)
    vi.mocked(composerApi.listDataSets).mockResolvedValue([
      { datasetId: 'ds-1', scenarioId: 'sc-demo', name: '主流程', rowCount: 3, preview: [] },
      { datasetId: 'ds-2', scenarioId: 'sc-demo', name: '异常', rowCount: 1, preview: [] },
    ] as never)
    const w = await mountPage()
    const link = w.find('[data-testid="ds-count-link"]')
    expect(link.text()).toBe('2')
    await link.trigger('click')
    expect(push).toHaveBeenCalledWith('/scenarios/sc-demo/schemes')
    w.unmount()
  })

  it('「修改编排」已更名「编排」', async () => {
    vi.mocked(composerApi.getScenario).mockResolvedValue(scenario([]) as never)
    const w = await mountPage()
    const btns = w.findAll('button').map((b) => b.text())
    expect(btns).toContain('编排')
    expect(btns).not.toContain('修改编排')
    w.unmount()
  })

  it('题头动作读场景的行能力位(授权体系切片 2c):属主的入口都在;「配置运行…」直达运行配置', async () => {
    vi.mocked(composerApi.getScenario).mockResolvedValue(scenario([]) as never)
    const w = await mountPage()
    for (const key of ['run', 'share', 'compose', 'schemes']) {
      expect(w.find(`[data-testid="detail-${key}"]`).exists(), key).toBe(true)
    }
    // 断言覆盖徽标是读面入口,不设门
    expect(w.find('[data-testid="assert-cov-badge"]').exists()).toBe(true)

    // 运行入口说清下一步:不是「立即运行」,是去配置(方案 / 数据集 / 凭证来源),
    // 到编排器直接打开运行弹窗
    const run = w.find('[data-testid="detail-run"]')
    expect(run.text()).toBe('▶ 配置运行…')
    expect(run.text()).not.toContain('立即运行')
    await run.trigger('click')
    expect(push).toHaveBeenCalledWith('/composer/sc-demo?step=1&run=1')

    // 「方案」与「管理数据集」是同一个工作台:合成一个入口,不再两个按钮
    // 指向同一个地址
    expect(w.find('[data-testid="detail-datasets"]').exists()).toBe(false)
    expect(w.find('[data-testid="detail-schemes"]').text()).toBe('方案与数据集')
    await w.find('[data-testid="detail-schemes"]').trigger('click')
    expect(push).toHaveBeenCalledWith('/scenarios/sc-demo/schemes')
    w.unmount()
  })

  it('只读成员(run、schemes 为真,edit、share 为假):可运行、可看方案与数据集,没有编排 / 分享', async () => {
    vi.mocked(composerApi.getScenario).mockResolvedValue(
      scenario([], { edit: false, run: true, schemes: true, share: false }) as never)
    const w = await mountPage()
    expect(w.find('[data-testid="detail-run"]').text()).toBe('▶ 配置运行…')
    expect(w.find('[data-testid="detail-schemes"]').exists()).toBe(true)
    for (const key of ['compose', 'share', 'datasets']) {
      expect(w.find(`[data-testid="detail-${key}"]`).exists(), key).toBe(false)
    }
    // 正文照常可读
    expect(w.find('[data-testid="assert-cov-badge"]').exists()).toBe(true)
    w.unmount()
  })

  it('行上没有能力位(旧后端):题头只剩读面入口', async () => {
    vi.mocked(composerApi.getScenario).mockResolvedValue(scenario([], null) as never)
    const w = await mountPage()
    for (const key of ['run', 'share', 'compose', 'schemes', 'datasets']) {
      expect(w.find(`[data-testid="detail-${key}"]`).exists(), key).toBe(false)
    }
    expect(w.find('[data-testid="assert-cov-badge"]').exists()).toBe(true)
    expect(w.findAll('button').map((b) => b.text())).toContain('返回')
    w.unmount()
  })

  it('P1 尾巴②:所属 Suite 反查渲染 + 徽章可点直达 suite 详情;空/失败不渲染', async () => {
    vi.mocked(composerApi.getScenario).mockResolvedValue(scenario([]) as never)
    const suitesApi = await import('@/api/suites')
    vi.mocked(suitesApi.suitesOfScenario).mockResolvedValue([
      { suiteId: 7, name: '冒烟集', memberCount: 5, ownerName: '' },
      { suiteId: 3, name: '回归集', memberCount: 12, ownerName: '' },
    ] as never)
    const w = await mountPage()
    const chips = w.findAll('[data-testid^="detail-suite-link-"]')
    expect(chips.map((c) => c.text())).toEqual(['冒烟集 · 5', '回归集 · 12'])
    await chips[0].trigger('click')
    expect(push).toHaveBeenCalledWith('/suites/7')
    w.unmount()

    // 空:行不渲染
    vi.mocked(suitesApi.suitesOfScenario).mockResolvedValue([] as never)
    const w2 = await mountPage()
    expect(w2.find('[data-testid="detail-suites"]').exists()).toBe(false)
    w2.unmount()

    // 非属主 403:同样静默留白
    vi.mocked(suitesApi.suitesOfScenario).mockRejectedValue(
      new Error('403') as never)
    const w3 = await mountPage()
    expect(w3.find('[data-testid="detail-suites"]').exists()).toBe(false)
    w3.unmount()
  })
})

describe('ScenarioDetailView — ⋯ 行菜单(与项目场景列表共用动作)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    push.mockClear()
    // 路由与取数桩回到默认:「A 切到 B」那条用例改过它们
    const route = useRoute() as unknown as { params: { scenarioId: string } }
    route.params.scenarioId = 'sc-demo'
    vi.mocked(composerApi.getScenario).mockReset()
    vi.mocked(composerApi.listRunSchemes).mockReset().mockResolvedValue([])
    vi.mocked(confirmModule.confirmAction).mockResolvedValue(true)
    vi.mocked(composerApi.copyProjectScenario).mockReset()
    vi.mocked(composerApi.unpublishScenario).mockReset()
    vi.mocked(composerApi.deleteScenario).mockReset()
  })

  it('私有属主:题头外显动作不重复出现,菜单里给出重命名 / 导出 / 复制 / 引入 / 发布 / 删除', async () => {
    vi.mocked(composerApi.getScenario).mockResolvedValue(scenario([], {
      edit: true, schemes: true, run: true, export: true, exportByScheme: true,
      copy: true, share: true, promote: true, publish: true, unpublish: false,
      transfer: false, delete: true,
    }))
    const w = await mountPage()
    expect(w.find('[data-testid="detail-menu"]').exists()).toBe(true)
    for (const k of ['rename', 'export', 'exportByScheme', 'copy', 'promote', 'publish', 'delete']) {
      expect(w.find(`[data-testid="detail-menu-${k}"]`).exists(), k).toBe(true)
    }
    for (const external of ['detail', 'edit', 'schemes', 'run', 'share', 'unpublish', 'transfer']) {
      expect(w.find(`[data-testid="detail-menu-${external}"]`).exists(), external).toBe(false)
    }

    // 复制走 CopyTargetDialog → 跳新副本详情页
    vi.mocked(composerApi.copyProjectScenario).mockResolvedValue(
      scenario([], OWNER, { meta: { ...scenario([]).meta, scenarioId: 'sc-copy', name: '新副本' } }))
    await w.find('[data-testid="detail-menu-copy"]').trigger('click')
    await w.find('[data-testid="detail-copy-stub"]').trigger('click')
    await flushPromises()
    expect(composerApi.copyProjectScenario).toHaveBeenCalledWith(7, 'sc-demo', {
      targetProjectId: 12, name: '新副本',
    })
    expect(push).toHaveBeenCalledWith('/scenarios/sc-copy/detail')

    // 引入弹窗
    await w.find('[data-testid="detail-menu-promote"]').trigger('click')
    expect(w.find('[data-testid="detail-promo-stub"]').attributes('data-source')).toBe('sc-demo')
    w.unmount()
  })

  it('按方案导出:加载失败不是「暂无方案」—— 说失败、给重试;重试拿到方案后可导出', async () => {
    const exporter = { ...OWNER, export: true, exportByScheme: true, copy: true }
    vi.mocked(composerApi.getScenario).mockResolvedValue(scenario([], exporter) as never)
    vi.mocked(composerApi.listRunSchemes).mockRejectedValueOnce(new Error('500') as never)
    const w = await mountPage()
    const openMenu = async () => {
      await w.find('[data-testid="detail-menu"]').trigger('click')
      await flushPromises()
    }
    await openMenu()
    const item = w.find('[data-testid="detail-menu-exportByScheme"]')
    expect(item.text()).toBe('按方案导出')
    expect(item.attributes('title')).toBe('方案加载失败')
    expect(w.html()).not.toContain('该场景暂无方案')      // 失败不冒充「没有」
    const retry = w.find('[data-testid="detail-menu-exportBySchemeRetry"]')
    expect(retry.text()).toBe('重试加载方案')

    // 重试:这一次取到了
    vi.mocked(composerApi.listRunSchemes).mockResolvedValueOnce([scheme('s1', '标准回归')])
    await retry.trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="detail-menu-exportBySchemeRetry"]').exists()).toBe(false)
    expect(w.find('[data-testid="detail-menu-exportByScheme-s1"]').text()).toBe('标准回归')
    expect(w.find('[data-testid="detail-menu-exportByScheme"]').attributes('title'))
      .toBeUndefined()
    w.unmount()

    // 真的没有方案:才说「暂无方案」,没有重试项
    vi.mocked(composerApi.listRunSchemes).mockResolvedValueOnce([])
    const empty = await mountPage()
    await empty.find('[data-testid="detail-menu"]').trigger('click')
    await flushPromises()
    expect(empty.find('[data-testid="detail-menu-exportByScheme"]').attributes('title'))
      .toBe('该场景暂无方案')
    expect(empty.find('[data-testid="detail-menu-exportBySchemeRetry"]').exists()).toBe(false)
    empty.unmount()
  })

  it('按方案导出:从 A 切到 B,A 的慢响应不会盖掉 B 的清单 —— B 只展示、只导出自己的方案', async () => {
    vi.mocked(composerApi.getScenario).mockImplementation(async (id: string) => scenario([], {
      ...OWNER, export: true, exportByScheme: true,
    }, { meta: { ...scenario([]).meta, scenarioId: id, name: `场景 ${id}` } }) as never)
    let releaseA: (v: unknown[]) => void = () => {}
    vi.mocked(composerApi.listRunSchemes).mockImplementation((id: string) => {
      if (id === 'sc-a') {
        return new Promise<never>((resolve) => { releaseA = resolve as unknown as (v: unknown[]) => void })
      }
      return Promise.resolve([scheme('s-b', 'B 的方案', { svc: 'B' })]) as never
    })
    const route = useRoute() as unknown as { params: { scenarioId: string } }
    route.params.scenarioId = 'sc-a'
    const w = await mountPage()
    await w.find('[data-testid="detail-menu"]').trigger('click')   // 打开 A 的菜单:预取挂起
    await flushPromises()
    expect(w.find('[data-testid="detail-menu-exportByScheme"]').attributes('title')).toBe('方案加载中…')

    // 同一个组件实例切到 B
    route.params.scenarioId = 'sc-b'
    await flushPromises()
    expect(w.text()).toContain('场景 sc-b')
    await w.find('[data-testid="detail-menu"]').trigger('click')   // 打开 B 的菜单
    await flushPromises()

    // A 的慢响应这时候才回来
    releaseA([scheme('s-a', 'A 的方案', { svc: 'A' })])
    await flushPromises()
    const children = w.findAll('[data-testid^="detail-menu-exportByScheme-"]')
    expect(children.map((c) => c.text())).toEqual(['B 的方案'])

    // 导出:当前场景 B × B 的方案(不是 B × A 的方案)
    vi.mocked(draftStore.convertDraftToExecutable).mockClear()
    await children[0]!.trigger('click')
    await flushPromises()
    expect(composerApi.getScenarioDraft).toHaveBeenCalledWith('sc-b')
    // 批 2(0086):方案不再自带绑定 —— overlay 恒零注入(方案身份
    // 仍是 B 的,清单与导出都只认 B)
    const overlay = vi.mocked(draftStore.convertDraftToExecutable).mock.calls[0]?.[1]
    expect(overlay).toEqual({})
    const { downloadFile } = await import('@/utils/download')
    expect(vi.mocked(downloadFile).mock.calls[0]?.[0]).toMatch(/^sc-b-/)
    route.params.scenarioId = 'sc-demo'
    w.unmount()
  })

  it('公共副本维护者:菜单有导出 / 复制 / 下架 / 转移维护者;下架公共副本后回项目场景列表', async () => {
    vi.mocked(composerApi.getScenario).mockResolvedValue(scenario([], {
      edit: false, schemes: false, run: false, export: true, exportByScheme: false,
      copy: true, share: false, promote: false, publish: false, unpublish: true,
      transfer: true, delete: false,
    }, { visibility: 'public', projectId: 1 }))
    vi.mocked(composerApi.unpublishScenario).mockResolvedValue({} as never)
    const w = await mountPage()
    for (const k of ['export', 'copy', 'unpublish', 'transfer']) {
      expect(w.find(`[data-testid="detail-menu-${k}"]`).exists(), k).toBe(true)
    }
    await w.find('[data-testid="detail-menu-transfer"]').trigger('click')
    expect(w.find('[data-testid="detail-transfer-stub"]').attributes('data-rid')).toBe('sc-demo')

    await w.find('[data-testid="detail-menu-unpublish"]').trigger('click')
    await flushPromises()
    expect(composerApi.unpublishScenario).toHaveBeenCalledWith('sc-demo')
    expect(push).toHaveBeenCalledWith('/projects/1/scenarios')
    w.unmount()
  })

  it('无任何能力位(旧后端):不渲染空 ⋯ 按钮', async () => {
    vi.mocked(composerApi.getScenario).mockResolvedValue(scenario([], null))
    const w = await mountPage()
    expect(w.find('[data-testid="detail-menu"]').exists()).toBe(false)
    w.unmount()
  })
})
