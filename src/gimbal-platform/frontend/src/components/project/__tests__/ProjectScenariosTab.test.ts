/**
 * ProjectScenariosTab — 行级能力位驱动(六列矩阵)+ 方案内联预览(自场景库
 * 旧页移植的 7 条)+ 导入 / 加入场景集接线。
 * 菜单项只随后端下发的 capabilities 变;组件不出现 kind / visibility 的
 * 授权判断(kind 只改文案)。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import ProjectScenariosTab from '@/components/project/ProjectScenariosTab.vue'
import * as composerApi from '@/api/scenario-composer'
import * as suitesApi from '@/api/suites'
import { confirmAction } from '@/utils/confirmAction'
import { toast, toastState } from '@/utils/toast'
import { ApiError } from '@/api/httpError'
import * as execConfigsApi from '@/api/execConfigs'
import type { ScenarioListItem, ScenarioCapabilities } from '@/types/scenario-composer'

vi.mock('@/api/scenario-composer', () => {
  const sch = (id: string, name: string, isDefault: boolean) => ({
    schemeId: id, name, isDefault, revision: 3, dataSetSelection: [], injectionEntryIds: [],
    serviceBindings: {}, options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
  })
  return {
    listProjectScenarios: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 20 }),
    fetchProjectScenarioFacets: vi.fn().mockResolvedValue(
      { modules: [], systems: [], tags: [], authors: [], priorities: [] }),
    listRunSchemes: vi.fn().mockResolvedValue([
      sch('s1', '标准回归', true), sch('s2', '边界值压测', false), sch('s3', '大促压测', false),
      sch('s4', '夜间巡检', false), sch('s5', '冒烟', false),
    ]),
    updateRunScheme: vi.fn().mockResolvedValue({}),
    runScenario: vi.fn().mockResolvedValue({ runId: 'run-1' }),
    // 第三步第二片:方案卡快捷运行先预检(默认通过;分流用例显式改)
    precheckRun: vi.fn(),
    getScenarioDraft: vi.fn(),
    schemeToRunRequest: (s: { schemeId: string; name: string; options: { n_runs: number; parallel: number } }, id: string) => ({
      scenarioId: id, schemeId: s.schemeId, schemeName: s.name, runOptions: s.options,
    }),
    executeProjectScenario: vi.fn().mockResolvedValue({ runId: 'run-px' }),
    copyProjectScenario: vi.fn().mockResolvedValue({ meta: { scenarioId: 'sc-copy', name: '副本' } }),
    listDataSets: vi.fn().mockResolvedValue([{ datasetId: 'd1' }]),
    updateScenario: vi.fn(),
    deleteScenario: vi.fn().mockResolvedValue(undefined),
  }
})

vi.mock('@/api/executions', () => ({
  listExecutions: vi.fn().mockResolvedValue({
    total: 3, page: 1, pageSize: 200,
    items: [
      { id: 5, scenario_id: 'sc-a', status: 'done', total_runs: 1, passed: 1, failed: 0, started_at: '2026-09-18T09:00:00', finished_at: '2026-09-18T10:00:00', has_scenario_snapshot: true, configSummary: { schemeId: 's1' } },
      { id: 4, scenario_id: 'sc-a', status: 'done', total_runs: 1, passed: 1, failed: 0, started_at: '2026-09-17T09:00:00', finished_at: '2026-09-17T10:00:00', has_scenario_snapshot: true, configSummary: { schemeId: 's3' } },
      { id: 3, scenario_id: 'sc-a', status: 'failed', total_runs: 1, passed: 0, failed: 1, started_at: '2026-09-16T09:00:00', finished_at: '2026-09-16T10:00:00', has_scenario_snapshot: true, configSummary: { schemeId: 's2' } },
    ],
  }),
}))

// 按方案导出走 plate /convert(经 scenario-draft store),单测不打真接口;
// 下载工具依赖 URL.createObjectURL(jsdom 无),一并 mock。
vi.mock('@/stores/scenario-draft', () => ({
  convertDraftToExecutable: vi.fn().mockResolvedValue({ converted: true }),
  schemeToOverlay: (s: { serviceBindings: Record<string, unknown> }) => ({ serviceBindings: s.serviceBindings }),
  // 方案卡自改造计划 S08 起读 stores/project(工作选择),那个 store 要用到草稿 store 的两个清理方法
  useScenarioDraftStore: () => ({ clearFor: vi.fn(), clearAll: vi.fn() }),
}))
vi.mock('@/utils/download', () => ({ downloadFile: vi.fn() }))
vi.mock('@/api/suites', () => ({
  listProjectSuites: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 100 }),
  addSuiteMembers: vi.fn(),
}))
vi.mock('@/api/scenario-filter-groups', () => ({
  listFilterGroups: vi.fn().mockResolvedValue([]),
}))
vi.mock('@/api/projects', () => ({ getDefaultPrivateSpaceId: vi.fn().mockResolvedValue(55) }))
// 确认走统一封装(批量删除 / 单条删除):jsdom 下无人可点,mock 掉
vi.mock('@/utils/confirmAction', () => ({ confirmAction: vi.fn(), promptAction: vi.fn() }))

/** 预检通过的最小结论(方案卡快捷运行先预检;默认全部通过) */
function precheckPass(over: Record<string, unknown> = {}): never {
  return {
    scenarioId: 'sc-a', schemeId: 's1', found: true, schemeFound: true, schemeValid: true,
    deadDatasetIds: [], danglingEntryIds: [], unboundServices: [], ...over,
  } as never
}
beforeEach(() => {
  vi.mocked(composerApi.precheckRun).mockReset()
  vi.mocked(composerApi.precheckRun).mockResolvedValue([precheckPass()])
  toastState.items.splice(0, toastState.items.length)
})

// ── 能力位夹具(与后端 tests/test_row_caps.py EXPECTED 同表)──────────
const CAPS = {
  privateOwner: {
    edit: true, schemes: true, run: true, export: true, exportByScheme: true,
    copy: true, share: true, promote: true, publish: true,
    unpublish: false, transfer: false, delete: true,
  },
  normalPadmin: {
    edit: true, schemes: true, run: true, export: true, exportByScheme: true,
    copy: true, share: false, promote: false, publish: true,
    unpublish: false, transfer: false, delete: true,
  },
  normalMember: {
    edit: true, schemes: true, run: true, export: true, exportByScheme: true,
    copy: true, share: false, promote: false, publish: false,
    unpublish: false, transfer: false, delete: true,
  },
  normalUser: {
    edit: false, schemes: true, run: true, export: true, exportByScheme: true,
    copy: true, share: false, promote: false, publish: false,
    unpublish: false, transfer: false, delete: false,
  },
  publicReader: {
    edit: false, schemes: false, run: false, export: true, exportByScheme: false,
    copy: true, share: false, promote: false, publish: false,
    unpublish: false, transfer: false, delete: false,
  },
  publicMaintainer: {
    edit: false, schemes: false, run: false, export: true, exportByScheme: false,
    copy: true, share: false, promote: false, publish: false,
    unpublish: true, transfer: true, delete: false,
  },
  archivedWriter: {
    edit: false, schemes: true, run: false, export: true, exportByScheme: true,
    copy: true, share: false, promote: false, publish: false,
    unpublish: false, transfer: false, delete: false,
  },
} satisfies Record<string, ScenarioCapabilities>

function row(
  id: string, schemeCount = 0, caps: ScenarioCapabilities = CAPS.privateOwner,
): ScenarioListItem {
  return {
    meta: {
      scenarioId: id, name: id, description: '', module: 'm', priority: 1,
      author: 'Alice', owner: 'Alice', tags: [], system: ['fin'],
      updateTime: '2026-09-15T15:13:00',
    },
    dataSetCount: 0, schemeCount, stepCount: 1, varCount: 0,
    tags: [], starred: false, visibility: 'private', projectId: 7,
    capabilities: caps, hasPublicCopy: false,
  }
}

function mountTab(
  rows: ScenarioListItem[] = [],
  props: {
    canCreate?: boolean; canPromote?: boolean; projectName?: string
    kind?: 'private' | 'normal' | 'public'
  } = {},
) {
  vi.mocked(composerApi.listProjectScenarios).mockResolvedValue(
    { items: rows, total: rows.length, page: 1, pageSize: 20 } as never)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/projects/:id/scenarios', component: { template: '<div/>' } },
      { path: '/composer/:scenarioId', component: { template: '<div/>' } },
      { path: '/scenarios/:scenarioId/detail', component: { template: '<div/>' } },
      { path: '/scenarios/:scenarioId/schemes', component: { template: '<div/>' } },
    ],
  })
  return mount(ProjectScenariosTab, {
    props: { projectId: 7, projectName: '订单项目', canCreate: true, kind: 'private', ...props },
    global: {
      plugins: [router],
      stubs: {
        RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
        FilterPopover: { template: '<div/>' },
        FilterGroups: { template: '<div/>' },
        ImportScenarioDialog: {
          props: ['open', 'bundle', 'projectId'],
          template: '<div data-testid="import-stub" :data-open="String(open)" :data-pid="String(projectId)" />',
        },
        AddToSuiteDialog: {
          props: ['open', 'scenarios', 'projectId'],
          template: '<div data-testid="ats-stub" :data-open="String(open)" :data-pid="String(projectId)" />',
        },
        ShareDialog: { template: '<div/>' },
        PromotionDialog: {
          props: ['open', 'kind', 'sourceId', 'sourceName', 'targetProjectId', 'targetProjectName'],
          template: '<div v-if="open" data-testid="promo-stub" :data-source="sourceId" :data-tpid="targetProjectId ?? \'\'" :data-tname="targetProjectName ?? \'\'" />',
        },
        ImportFromSpaceDialog: {
          props: ['open', 'kind'],
          emits: ['close', 'select'],
          template: '<button v-if="open" data-testid="import-space-stub" @click="$emit(\'select\', \'sc-mine\', \'私有场景\')" />',
        },
        CopyTargetDialog: {
          props: ['open', 'kind', 'sourceName', 'sourceProjectId'],
          emits: ['close', 'confirm'],
          template: '<button v-if="open" data-testid="copy-stub" :data-src="sourceName" @click="$emit(\'confirm\', 12, \'新副本\')" />',
        },
        TransferMaintenanceDialog: {
          props: ['open', 'resource', 'resourceId', 'resourceName'],
          emits: ['close', 'done'],
          template: '<div v-if="open" data-testid="transfer-stub" :data-res="resource" :data-rid="resourceId" />',
        },
        DropdownMenu: { template: '<div><slot /></div>' },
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
}

const tid = (w: ReturnType<typeof mountTab>, key: string, id = 'sc-a') =>
  w.find(`[data-testid="prj-scen-${key}-${id}"]`)
/** 打开行菜单后当前渲染的菜单项 key 集(不含子菜单项)。 */
async function menuKeys(w: ReturnType<typeof mountTab>, id = 'sc-a'): Promise<string[]> {
  await w.find(`[data-testid="prj-scen-more-${id}"]`).trigger('click')
  await flushPromises()
  return w.findAll('[data-testid^="prj-scen-"]')
    .map((e) => e.attributes('data-testid')!)
    .filter((t) => t.startsWith('prj-scen-') && t.endsWith(`-${id}`)
      && t !== `prj-scen-${id}`          // 行本体
      && !t.includes('-more-') && !t.includes('-name-') && !t.includes('-select-')
      && !t.includes('-scheme-chip-') && !t.includes('-scheme-create-')
      && !t.includes('-export-scheme-'))
    .map((t) => t.slice('prj-scen-'.length, -(`-${id}`).length))
}

describe('ProjectScenariosTab · 行菜单六列矩阵(只消费能力位)', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it.each([
    ['私有属主', CAPS.privateOwner, ['detail', 'edit', 'rename', 'schemes', 'run', 'export', 'exportByScheme', 'copy', 'share', 'promote', 'publish', 'delete']],
    ['协作 · 项目管理员', CAPS.normalPadmin, ['detail', 'edit', 'rename', 'schemes', 'run', 'export', 'exportByScheme', 'copy', 'publish', 'delete']],
    ['协作 · 开发者', CAPS.normalMember, ['detail', 'edit', 'rename', 'schemes', 'run', 'export', 'exportByScheme', 'copy', 'delete']],
    ['协作 · 只读成员(edit=false、run=true)', CAPS.normalUser, ['detail', 'schemes', 'run', 'export', 'exportByScheme', 'copy']],
    ['公共 · 读者', CAPS.publicReader, ['detail', 'export', 'copy']],
    ['公共 · 维护者(下架 + 转移在、运行 / 编辑不在)', CAPS.publicMaintainer, ['detail', 'export', 'copy', 'unpublish', 'transfer']],
    ['归档', CAPS.archivedWriter, ['detail', 'schemes', 'export', 'exportByScheme', 'copy']],
  ] as const)('%s', async (_name, caps, expected) => {
    const w = mountTab([row('sc-a', 0, caps)])
    await flushPromises()
    expect(await menuKeys(w)).toEqual(expected)
    w.unmount()
  })

  it('能力位缺失 = 只读:只剩查看详情', async () => {
    const r = row('sc-a'); delete r.capabilities
    const w = mountTab([r])
    await flushPromises()
    expect(await menuKeys(w)).toEqual(['detail'])
    w.unmount()
  })

  it('文案:复制统一「复制…」;引入「引入到项目…」;有公共版 → 更新公共版', async () => {
    const w = mountTab([row('sc-a', 0, CAPS.normalMember)], { kind: 'normal' })
    await flushPromises()
    await w.find('[data-testid="prj-scen-more-sc-a"]').trigger('click')
    await flushPromises()
    expect(tid(w, 'copy').text()).toBe('复制…')
    w.unmount()

    const published = { ...row('sc-b', 0, CAPS.privateOwner), hasPublicCopy: true }
    const w2 = mountTab([published])
    await flushPromises()
    await w2.find('[data-testid="prj-scen-more-sc-b"]').trigger('click')
    await flushPromises()
    expect(tid(w2, 'copy', 'sc-b').text()).toBe('复制…')
    expect(tid(w2, 'promote', 'sc-b').text()).toBe('引入到项目…')
    expect(tid(w2, 'publish', 'sc-b').text()).toBe('更新公共版')
    expect(w2.text()).toContain('已有公共版')
    w2.unmount()
  })

  it('行菜单「复制…」开选目标弹窗,确认后带目标与名称调 copyProjectScenario;「转移维护者…」开转移弹窗', async () => {
    vi.mocked(composerApi.copyProjectScenario).mockClear()
    const w = mountTab([row('sc-a', 0, CAPS.publicMaintainer)], { kind: 'public' })
    await flushPromises()
    await w.find('[data-testid="prj-scen-more-sc-a"]').trigger('click')
    await flushPromises()
    await tid(w, 'copy').trigger('click')
    await flushPromises()
    const copyStub = w.find('[data-testid="copy-stub"]')
    expect(copyStub.exists()).toBe(true)
    await copyStub.trigger('click')
    await flushPromises()
    expect(composerApi.copyProjectScenario).toHaveBeenCalledWith(
      7, 'sc-a', { targetProjectId: 12, name: '新副本' })

    await tid(w, 'transfer').trigger('click')
    await flushPromises()
    const tStub = w.find('[data-testid="transfer-stub"]')
    expect(tStub.exists()).toBe(true)
    expect(tStub.attributes('data-res')).toBe('scenarios')
    expect(tStub.attributes('data-rid')).toBe('sc-a')
    w.unmount()
  })

  it('项目侧「从我的空间引入…」:按 canPromote 显示,选定私有源后把当前项目设为固定目标', async () => {
    const hidden = mountTab([row('sc-a')], { canPromote: false, kind: 'private' })
    await flushPromises()
    expect(hidden.find('[data-testid="prj-scen-import-space"]').exists()).toBe(false)
    hidden.unmount()

    const w = mountTab([row('sc-a')], { canPromote: true, kind: 'normal', projectName: '结算项目' })
    await flushPromises()
    await w.find('[data-testid="prj-scen-import-space"]').trigger('click')
    await flushPromises()
    await w.find('[data-testid="import-space-stub"]').trigger('click')
    await flushPromises()
    const promo = w.find('[data-testid="promo-stub"]')
    expect(promo.exists()).toBe(true)
    expect(promo.attributes('data-source')).toBe('sc-mine')
    expect(promo.attributes('data-tpid')).toBe('7')
    expect(promo.attributes('data-tname')).toBe('结算项目')
    w.unmount()
  })

  it('执行项走项目 execute 面(数据集全集 + 无 schemeId);文案说清是直接发起', async () => {
    const w = mountTab([row('sc-a', 0, CAPS.normalUser)], { canCreate: false, kind: 'normal' })
    await flushPromises()
    await w.find('[data-testid="prj-scen-more-sc-a"]').trigger('click')
    await flushPromises()
    // 这一下真的会产生执行记录:文案不能只写「执行」
    expect(tid(w, 'run').text()).toBe('用全部数据集执行')
    expect(tid(w, 'run').attributes('title')).toBe('不选方案与数据集,直接发起一次验证执行')
    await tid(w, 'run').trigger('click')
    await flushPromises()
    expect(composerApi.executeProjectScenario).toHaveBeenCalledWith(
      7, 'sc-a', { dataSetIds: ['d1'] })
    w.unmount()
  })

  it('按方案导出:加载失败说「失败」并给重试,不冒充「暂无方案」;重试取到后可导出', async () => {
    vi.mocked(composerApi.listRunSchemes).mockRejectedValueOnce(new Error('500'))
    const w = mountTab([row('sc-a', 2)])
    await flushPromises()
    await w.find('[data-testid="prj-scen-more-sc-a"]').trigger('click')
    await flushPromises()
    const item = tid(w, 'exportByScheme')
    expect(item.attributes('title')).toBe('方案加载失败')
    expect(w.html()).not.toContain('该场景暂无方案')       // 失败 ≠ 没有
    const retry = tid(w, 'exportBySchemeRetry')
    expect(retry.text()).toBe('重试加载方案')

    // 重试:这一次取到了 → 子菜单里是方案
    vi.mocked(composerApi.listRunSchemes).mockResolvedValueOnce([
      { schemeId: 'sX', name: '重试拿到的方案', isDefault: true, dataSetSelection: [],
        injectionEntryIds: [], serviceBindings: {}, options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null } },
    ] as never)
    await retry.trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="prj-scen-exportBySchemeRetry-sc-a"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-scen-export-scheme-sX"]').text()).toBe('重试拿到的方案')
    w.unmount()
  })

  it('行内方案面板:加载失败给说明与重试,不显示成「没有方案」', async () => {
    vi.mocked(composerApi.listRunSchemes).mockRejectedValueOnce(new Error('500'))
    const w = mountTab([row('sc-a', 2)])
    await flushPromises()
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
    await flushPromises()
    const failed = w.find('[data-testid="prj-scen-scheme-error-sc-a"]')
    expect(failed.text()).toContain('方案加载失败')
    expect(w.find('.scheme-card').exists()).toBe(false)

    await failed.find('button').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="prj-scen-scheme-error-sc-a"]').exists()).toBe(false)
    expect(w.findAll('.scheme-card').length).toBe(3)       // 默认 mock:预览最多 3 张
    w.unmount()
  })

  it('方案 chip 随能力位:公共不暴露;只读成员可展开(不可改但可跑)', async () => {
    const pub = mountTab([row('sc-a', 5, CAPS.publicReader)])
    await flushPromises()
    expect(pub.find('[data-testid="prj-scen-scheme-chip-sc-a"]').exists()).toBe(false)
    pub.unmount()

    const ro = mountTab([row('sc-a', 5, CAPS.normalUser)], { canCreate: false, kind: 'normal' })
    await flushPromises()
    await ro.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
    await flushPromises()
    // 次数 / 并发徽章全部禁用(只读:edit=false),运行入口仍在(run=true)
    expect(ro.findAll('.mini-badge').filter((b) => !(b.element as HTMLButtonElement).disabled).length).toBe(0)
    expect(ro.find('.run-link').exists()).toBe(true)
    await ro.find('.run-link').trigger('click')
    await flushPromises()
    // 协作项目:先选凭证来源
    expect(ro.find('[data-testid="quickrun-cred"]').exists()).toBe(true)
    await ro.find('[data-testid="quickrun-run"]').trigger('click')
    await flushPromises()
    expect(composerApi.runScenario).toHaveBeenCalledWith(
      expect.objectContaining({ scenarioId: 'sc-a', schemeId: 's1' }))
    ro.unmount()
  })
})

describe('ProjectScenariosTab · 方案内联预览(自场景库旧页移植)', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('有方案的行显示 chip,无方案行显示虚线「+ 创建方案」', async () => {
    const w = mountTab([row('sc-a', 5), row('sc-hello', 0)])
    await flushPromises()
    expect(w.text()).toContain('sc-a')
    expect(w.text()).toContain('sc-hello')
    expect(w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').text()).toContain('5 个方案')
    expect(w.find('[data-testid="prj-scen-scheme-create-sc-hello"]').exists()).toBe(true)
    w.unmount()
  })

  it('展开方案面板:≤3 卡 + 溢出 tile;默认徽章与最近执行状态', async () => {
    const w = mountTab([row('sc-a', 5)])
    await flushPromises()
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
    await flushPromises()
    const cards = w.findAll('.scheme-card')
    expect(cards.length).toBe(3)
    expect(cards[0].text()).toContain('默认')
    expect(cards[0].text()).toContain('完成')
    expect(cards[0].classes()).toContain('st-ok')
    expect(cards[1].text()).toContain('失败')
    expect(cards[1].classes()).toContain('st-bad')
    expect(w.find('.scheme-manage-tile').text()).toContain('还有 2 个')
    w.unmount()
  })

  it('并发内联编辑落 updateRunScheme', async () => {
    const w = mountTab([row('sc-a', 5)])
    await flushPromises()
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
    await flushPromises()
    const badge = w.findAll('.mini-badge').find((b) => b.text().includes('并发'))!
    await badge.trigger('click')
    const input = w.find('.mini-badge.editing input')
    await input.setValue('4')
    await input.trigger('blur')
    await flushPromises()
    // 整份方案回传,带读取时的版本(第二十六轮评审 P2-01:不带版本,这一页加载
    // 之后别人刚改的固定配置会被旧缓存盖回去)
    const [s1] = await composerApi.listRunSchemes('sc-a')
    const { schemeId: _schemeId, isDefault: _isDefault, ...body } = s1
    expect(composerApi.updateRunScheme).toHaveBeenCalledWith('sc-a', 's1', {
      ...body, options: { ...s1.options, parallel: 4 }, expectedRevision: 3,
    })
    w.unmount()
  })

  it('方案在别处改过(409 scheme_revision_conflict):不提示成功,刷新成最新的一份并请用户重做', async () => {
    // 这一页加载时:方案固定的是 #7、第 3 版;别人已改成固定 #9、第 4 版
    const fresh = await composerApi.listRunSchemes('sc-a')
    const stale = { ...fresh[0], execConfigId: 7 }
    const latest = [{ ...fresh[0], revision: 4, execConfigId: 9 }, ...fresh.slice(1)]
    const list = vi.mocked(composerApi.listRunSchemes)
    const original = list.getMockImplementation()!
    let served = 0
    list.mockImplementation(async () => (++served === 1 ? [stale, ...fresh.slice(1)] : latest) as never)
    const put = vi.mocked(composerApi.updateRunScheme)
    put.mockRejectedValueOnce(new ApiError(409, 'scheme_revision_conflict', '方案已在别处修改'))
    const w = mountTab([row('sc-a', 5)])
    try {
      await flushPromises()
      await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
      await flushPromises()
      const badge = w.findAll('.mini-badge').find((b) => b.text().includes('并发'))!
      await badge.trigger('click')
      const input = w.find('.mini-badge.editing input')
      await input.setValue('4')
      await input.trigger('blur')
      await flushPromises()

      expect(put).toHaveBeenCalledTimes(1)
      // 回传的是这一页读到的那一份(固定 #7、第 3 版)—— 后端据此判对不上,没有写入
      expect(put.mock.calls[0][2]).toMatchObject({ expectedRevision: 3, execConfigId: 7 })
      expect(served).toBe(2)                        // 冲突后重取了一次
      const toasts = toastState.items.map((t) => `${t.kind}:${t.message}`)
      expect(toasts).toContain('error:方案 标准回归 已被他人修改,已刷新为最新内容,请重新操作')
      expect(toasts.some((t) => t.startsWith('success:已更新'))).toBe(false)
    } finally {
      w.unmount()
      list.mockImplementation(original)
    }
  })

  it('内联编辑的其它失败照旧报「更新方案失败」,不当作版本冲突', async () => {
    vi.mocked(composerApi.updateRunScheme).mockRejectedValueOnce(
      new ApiError(500, 500, '数据库不可用'))
    const w = mountTab([row('sc-a', 5)])
    await flushPromises()
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
    await flushPromises()
    const badge = w.findAll('.mini-badge').find((b) => b.text().includes('并发'))!
    await badge.trigger('click')
    const input = w.find('.mini-badge.editing input')
    await input.setValue('4')
    await input.trigger('blur')
    await flushPromises()
    const toasts = toastState.items.map((t) => `${t.kind}:${t.message}`)
    expect(toasts).toContain('error:更新方案失败: 数据库不可用')
    expect(toasts.some((t) => t.includes('已被他人修改'))).toBe(false)
    w.unmount()
  })

  it('▶ 执行按方案物化 RunRequest 发起', async () => {
    const w = mountTab([row('sc-a', 5)])
    await flushPromises()
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
    await flushPromises()
    await w.find('.run-link').trigger('click')
    await flushPromises()
    // 先预检(与发起同一份入参)再直发 —— 分流用例见下一个 describe
    expect(composerApi.precheckRun).toHaveBeenCalledTimes(1)
    expect(composerApi.runScenario).toHaveBeenCalledWith(
      expect.objectContaining({ scenarioId: 'sc-a', schemeId: 's1' }),
    )
    w.unmount()
  })

  it('FE-01 在飞守卫:执行未落定时双击不双发,释放后可再发', async () => {
    vi.mocked(composerApi.runScenario).mockClear()
    let release!: (v: { runId: string }) => void
    vi.mocked(composerApi.runScenario).mockReturnValueOnce(
      new Promise((r) => { release = r as (v: { runId: string }) => void }))
    const w = mountTab([row('sc-a', 5)])
    await flushPromises()
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
    await flushPromises()
    const btn = w.find('.run-link')
    await btn.trigger('click')
    await btn.trigger('click')        // 在飞:per-scheme busy 集已含 → 早退
    await flushPromises()             // 先预检再发起:预检回完才到发起
    expect(composerApi.precheckRun).toHaveBeenCalledTimes(1)
    expect(composerApi.runScenario).toHaveBeenCalledTimes(1)
    release({ runId: 'run-x' })
    await flushPromises()
    await btn.trigger('click')        // finally 已释放 → 可再发(非粘死)
    expect(composerApi.runScenario).toHaveBeenCalledTimes(2)
    release({ runId: 'run-y' })
    await flushPromises()
    w.unmount()
  })

  it('并发越界被拦下,不落 updateRunScheme', async () => {
    const w = mountTab([row('sc-a', 5)])
    await flushPromises()
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
    await flushPromises()
    const badge = w.findAll('.mini-badge').find((b) => b.text().includes('并发'))!
    await badge.trigger('click')
    const input = w.find('.mini-badge.editing input')
    // 不清 mock 史 → 断言「调用数不增加」而非 not.toHaveBeenCalled
    const put = vi.mocked(composerApi.updateRunScheme)
    const before = put.mock.calls.length
    await input.setValue('9999')      // 上限 64;input 的 max 只是装饰
    await input.trigger('blur')
    await flushPromises()
    expect(put.mock.calls.length).toBe(before)
    w.unmount()
  })

  it('按方案导出走行菜单子菜单 —— 同名方案以 schemeId 区分不串台', async () => {
    vi.mocked(composerApi.listRunSchemes).mockResolvedValueOnce([
      { schemeId: 'sX', name: '同名方案', isDefault: true, dataSetSelection: [],
        injectionEntryIds: [], serviceBindings: {}, options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null } },
      { schemeId: 'sY', name: '同名方案', isDefault: false, dataSetSelection: [],
        injectionEntryIds: [], serviceBindings: {}, options: { step_from: null, step_to: null, n_runs: 2, parallel: 3, subscribe: null } },
    ] as never)
    const { downloadFile } = await import('@/utils/download')
    const w = mountTab([row('sc-a', 2)])
    await flushPromises()
    // 打开行菜单 → 预取方案 → 子菜单项按 schemeId 渲染
    await w.find('.more-btn').trigger('click')
    await flushPromises()
    const items = w.findAll('[data-testid^="prj-scen-export-scheme-"]')
    const keys = items.map((i) => i.attributes('data-testid'))
    // 以 name 为键时这里会是两个一模一样的 '同名方案' → 点第二个仍拿第一个
    expect(keys).toContain('prj-scen-export-scheme-sX')
    expect(keys).toContain('prj-scen-export-scheme-sY')
    expect(new Set(keys).size).toBe(keys.length)
    await items.find((i) => i.attributes('data-testid') === 'prj-scen-export-scheme-sY')!.trigger('click')
    await flushPromises()
    expect(downloadFile).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('再次展开强刷执行状态:「执行中」旧照在执行完成后不得残留', async () => {
    const { listExecutions } = await import('@/api/executions')
    const mk = (status: string, extra: Record<string, unknown> = {}) => ({
      id: 9, scenario_id: 'sc-a', status, total_runs: 1, passed: 0, failed: 0,
      started_at: '2026-09-23T09:00:00', finished_at: null,
      has_scenario_snapshot: true, configSummary: { schemeId: 's1' }, ...extra,
    })
    vi.mocked(listExecutions).mockResolvedValue({
      total: 1, page: 1, pageSize: 200, items: [mk('running')],
    } as never)
    const w = mountTab([row('sc-a', 5)])
    await flushPromises()
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
    await flushPromises()
    expect(w.find('.scheme-card').text()).toContain('执行中')
    // 服务端已终态(此时执行记录页能看到「已完成」)
    vi.mocked(listExecutions).mockResolvedValue({
      total: 1, page: 1, pageSize: 200,
      items: [mk('done', { passed: 1, finished_at: '2026-09-23T09:01:00' })],
    } as never)
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')   // 收起
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')   // 再展开 → 强刷拿新状态
    await flushPromises()
    const card = w.find('.scheme-card')
    expect(card.text()).toContain('完成')
    expect(card.classes()).toContain('st-ok')
    w.unmount()
  })
})

describe('ProjectScenariosTab · 方案卡快捷运行先预检(第三步第二片,台账 §3.141)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.mocked(composerApi.runScenario).mockClear()
  })

  /** 展开行内方案面板、点第一张卡的 ▶(私有项目:直接进入预检 → 发起) */
  async function quickRun(w: ReturnType<typeof mountTab>) {
    await flushPromises()
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
    await flushPromises()
    await w.find('.run-link').trigger('click')
    await flushPromises()
  }
  const pushSpy = (w: ReturnType<typeof mountTab>) =>
    vi.spyOn(w.vm.$router, 'push').mockResolvedValue(undefined)
  const toasts = () => toastState.items.map((t) => `${t.kind}:${t.message}`)

  it('先预检、通过才直发:入参与发起同源(同一份方案物化、同一凭证来源、同一对方案版本)', async () => {
    const sch = (id: string, name: string, isDefault: boolean) => ({
      schemeId: id, name, isDefault, revision: 3, schemeUid: `u-${id}`,
      dataSetSelection: [], injectionEntryIds: [],
      serviceBindings: { fin: { alias: 'qa1' } },
      options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
    })
    vi.mocked(composerApi.listRunSchemes).mockResolvedValue([
      sch('s1', '标准回归', true), sch('s2', '边界值', false)])
    const w = mountTab([row('sc-a', 2)])
    const push = pushSpy(w)
    await quickRun(w)
    expect(composerApi.precheckRun).toHaveBeenCalledTimes(1)
    // 预检入参:方案绑定取发起那一份(mock 的 schemeToRunRequest 不带绑定 → 显式空 {})
    expect(vi.mocked(composerApi.precheckRun).mock.calls[0]![0]).toEqual([{
      scenarioId: 'sc-a', schemeId: 's1',
      serviceBindings: {}, credentialSource: 'personal',
      expectedRevision: 3, expectedSchemeUid: 'u-s1',
    }])
    // 发起:同一份请求体 + 同一对版本(预检过了、发起时方案又变了由后端核对)
    expect(composerApi.runScenario).toHaveBeenCalledWith(expect.objectContaining({
      scenarioId: 'sc-a', schemeId: 's1', expectedRevision: 3, expectedSchemeUid: 'u-s1' }))
    expect(push).not.toHaveBeenCalled()
    expect(toasts().some((t) => t.includes('已发起执行 run-1'))).toBe(true)
  })

  it('固定了执行配置的方案:卡头出「固定 · 某某」,名字取本人个人配置 + 本项目的项目配置', async () => {
    vi.spyOn(execConfigsApi, 'listExecConfigs').mockResolvedValue(
      [{ id: 5, name: '我的 SIT', isDefault: false, revision: 0, systems: [] }] as never)
    vi.spyOn(execConfigsApi, 'listProjectExecConfigs').mockResolvedValue(
      [{ id: 2, name: '压测', isDefault: false, revision: 0, systems: [] }] as never)
    const sch = (id: string, name: string, isDefault: boolean) => ({
      schemeId: id, name, isDefault, dataSetSelection: [], injectionEntryIds: [],
      serviceBindings: {}, options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
    })
    vi.mocked(composerApi.listRunSchemes).mockResolvedValue([
      { ...sch('s1', '标准回归', true), execConfigId: 2 }, sch('s2', '边界值', false),
    ] as never)
    const w = mountTab([row('sc-a', 2)])
    await flushPromises()
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
    await flushPromises()
    // 项目 id 随行传给方案面板 → 名字取本项目的项目配置
    expect(execConfigsApi.listProjectExecConfigs).toHaveBeenCalledWith(7)
    const pins = w.findAll('[data-testid="scheme-card-pin"]')
    expect(pins.map((p) => p.text())).toEqual(['固定 · 压测'])
  })

  it('列表加载、展开面板时不预检(点 ▶ 才预检)', async () => {
    const w = mountTab([row('sc-a', 2)])
    await flushPromises()
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
    await flushPromises()
    expect(w.findAll('.scheme-card').length).toBeGreaterThan(0)
    expect(composerApi.precheckRun).not.toHaveBeenCalled()
  })

  it('预检未过 → 不直发,转运行弹窗(runScheme 深链,场景与方案都保留);toast 说清没有直接发起', async () => {
    vi.mocked(composerApi.precheckRun).mockResolvedValue(
      [precheckPass({ schemeValid: false, unboundServices: ['fin'] })])
    const w = mountTab([row('sc-a', 2)])
    const push = pushSpy(w)
    await quickRun(w)
    expect(composerApi.runScenario).not.toHaveBeenCalled()
    expect(push).toHaveBeenCalledWith('/composer/sc-a?step=1&runScheme=s1')
    expect(toasts().some((t) => t === 'info:预检未过:没有直接发起 — 已转到运行弹窗,查看原因与去处')).toBe(true)
  })

  it('预检没完成(查表失败 / 预检没应答)→ 都不直发、都转弹窗,不当成执行失败', async () => {
    vi.mocked(composerApi.precheckRun)
      .mockResolvedValueOnce([precheckPass({
        schemeValid: false, checkError: { code: 'address_lookup_failed', message: '部署地址查表失败' } })])
      .mockRejectedValueOnce(new Error('network'))
    const w = mountTab([row('sc-a', 2)])
    const push = pushSpy(w)
    await quickRun(w)
    expect(push).toHaveBeenCalledTimes(1)
    await w.find('.run-link').trigger('click')      // 第二次:预检没应答
    await flushPromises()
    expect(composerApi.runScenario).not.toHaveBeenCalled()
    expect(push).toHaveBeenCalledTimes(2)
    expect(toasts().filter((t) => t.includes('预检没完成(没有结论)')).length).toBe(2)
    expect(toasts().some((t) => t.startsWith('error:执行失败'))).toBe(false)
  })

  it('方案版本冲突 → 转弹窗,toast 说「方案在别处改过」(弹窗按最新方案重算)', async () => {
    vi.mocked(composerApi.precheckRun).mockResolvedValue([precheckPass({
      schemeValid: false,
      contextError: { code: 'scheme_revision_conflict', expectedRevision: 3, currentRevision: 4 },
    })])
    const w = mountTab([row('sc-a', 2)])
    const push = pushSpy(w)
    await quickRun(w)
    expect(composerApi.runScenario).not.toHaveBeenCalled()
    expect(push).toHaveBeenCalledWith('/composer/sc-a?step=1&runScheme=s1')
    expect(toasts().some((t) => t.includes('方案在别处改过:没有直接发起'))).toBe(true)
  })

  it('协作项目选了项目凭证:预检按项目凭证判;未过转弹窗时深链带 runCred=project(不静默换回个人)', async () => {
    vi.mocked(composerApi.precheckRun).mockResolvedValue(
      [precheckPass({ schemeValid: false, projectMissingAuths: ['qa1'] })])
    const w = mountTab([row('sc-a', 2)], { kind: 'normal' })
    const push = pushSpy(w)
    await flushPromises()
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
    await flushPromises()
    await w.find('.run-link').trigger('click')
    await w.get('[data-testid="quickrun-cred-source"]').setValue('project')
    await w.find('[data-testid="quickrun-run"]').trigger('click')
    await flushPromises()
    expect(vi.mocked(composerApi.precheckRun).mock.calls[0]![0][0])
      .toEqual(expect.objectContaining({ credentialSource: 'project' }))
    expect(composerApi.runScenario).not.toHaveBeenCalled()
    expect(push).toHaveBeenCalledWith('/composer/sc-a?step=1&runScheme=s1&runCred=project')
  })

  it('项目凭证预检通过:直发带 credentialSource=project', async () => {
    const w = mountTab([row('sc-a', 2)], { kind: 'normal' })
    await flushPromises()
    await w.find('[data-testid="prj-scen-scheme-chip-sc-a"]').trigger('click')
    await flushPromises()
    await w.find('.run-link').trigger('click')
    await w.get('[data-testid="quickrun-cred-source"]').setValue('project')
    await w.find('[data-testid="quickrun-run"]').trigger('click')
    await flushPromises()
    expect(composerApi.runScenario).toHaveBeenCalledWith(
      expect.objectContaining({ schemeId: 's1', credentialSource: 'project' }))
  })

  it('预检过了、发起时后端核对版本后拒(409 scheme_revision_conflict)→ 转弹窗,不当成普通失败', async () => {
    vi.mocked(composerApi.runScenario).mockRejectedValueOnce(
      new ApiError(409, 'scheme_revision_conflict', '方案已发生变化'))
    const w = mountTab([row('sc-a', 2)])
    const push = pushSpy(w)
    await quickRun(w)
    expect(composerApi.runScenario).toHaveBeenCalledTimes(1)
    expect(push).toHaveBeenCalledWith('/composer/sc-a?step=1&runScheme=s1')
    expect(toasts().some((t) => t.includes('方案在别处改过:没有直接发起'))).toBe(true)
    expect(toasts().some((t) => t.startsWith('error:执行失败'))).toBe(false)
  })

  it('发起段的其他失败照旧 toast「执行失败」,不转弹窗', async () => {
    vi.mocked(composerApi.runScenario).mockRejectedValueOnce(
      new ApiError(409, 'too_many_runs', '超过单次执行上限'))
    const w = mountTab([row('sc-a', 2)])
    const push = pushSpy(w)
    await quickRun(w)
    expect(push).not.toHaveBeenCalled()
    expect(toasts().some((t) => t.startsWith('error:执行失败'))).toBe(true)
  })
})

describe('ProjectScenariosTab · 导入 / 加入场景集接线', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('容器级动作随 canCreate(表 C content.create):无权不见新建 / 导入 / 加入场景集', async () => {
    const w = mountTab([row('sc-a')], { canCreate: false })
    await flushPromises()
    expect(w.find('[data-testid="prj-scen-new"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-scen-import"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-scen-add-suite"]').exists()).toBe(false)
    w.unmount()
  })

  it('选 JSON 文件 → 导入确认单带本项目 projectId', async () => {
    const w = mountTab([row('sc-a')])
    await flushPromises()
    expect(w.find('[data-testid="import-stub"]').attributes('data-pid')).toBe('7')
    const file = { size: 10, text: async () => JSON.stringify({ scenarioId: 'x', meta: {}, steps: [] }) } as unknown as File
    const input = w.find('[data-testid="prj-scen-import-file"]')
    Object.defineProperty(input.element, 'files', { value: [file] })
    await input.trigger('change')
    await flushPromises()
    expect(w.find('[data-testid="import-stub"]').attributes('data-open')).toBe('true')
    w.unmount()
  })

  it('勾选行 → 加入场景集 (N) → 弹窗带本项目 projectId', async () => {
    const w = mountTab([row('sc-a'), row('sc-b')])
    await flushPromises()
    const btn = w.find('[data-testid="prj-scen-add-suite"]')
    expect((btn.element as HTMLButtonElement).disabled).toBe(true)
    await w.find('[data-testid="prj-scen-select-sc-a"]').setValue(true)
    await w.find('[data-testid="prj-scen-select-sc-b"]').setValue(true)
    expect(w.find('[data-testid="prj-scen-add-suite"]').text()).toContain('(2)')
    await w.find('[data-testid="prj-scen-add-suite"]').trigger('click')
    await flushPromises()
    const stub = w.find('[data-testid="ats-stub"]')
    expect(stub.attributes('data-open')).toBe('true')
    expect(stub.attributes('data-pid')).toBe('7')
    expect(suitesApi.listProjectSuites).toHaveBeenCalledWith(7, { page_size: 100 })
    w.unmount()
  })
})

describe('ProjectScenariosTab · 批量删除(梳理稿新增 9,只做批量删除)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    // 模块 mock 不随 restoreAllMocks 回到工厂默认:每个用例自己声明确认结果
    vi.mocked(confirmAction).mockReset()
    vi.mocked(composerApi.deleteScenario).mockResolvedValue(undefined)
  })
  afterEach(() => vi.restoreAllMocks())

  const del = (w: ReturnType<typeof mountTab>) =>
    w.find('[data-testid="prj-scen-batch-del"]')
  const sel = (w: ReturnType<typeof mountTab>, id: string) =>
    w.find(`[data-testid="prj-scen-select-${id}"]`)
  const checked = (w: ReturnType<typeof mountTab>, id: string) =>
    (sel(w, id).element as HTMLInputElement).checked

  it('行都不能删:勾选列照旧(创建权,给加入场景集用),「删除」不出', async () => {
    const w = mountTab([row('sc-a', 0, CAPS.normalUser)])
    await flushPromises()
    expect(sel(w, 'sc-a').exists()).toBe(true)
    expect(del(w).exists()).toBe(false)
    w.unmount()
  })

  it('没有创建权但行能删:出勾选列与「删除」,不出「加入场景集」(各看各的资格)', async () => {
    const w = mountTab([row('sc-a')], { canCreate: false })
    await flushPromises()
    expect(sel(w, 'sc-a').exists()).toBe(true)
    expect(del(w).exists()).toBe(true)
    expect(w.find('[data-testid="prj-scen-add-suite"]').exists()).toBe(false)
    w.unmount()
  })

  it('没有创建权、行也不能删:勾选列与「删除」都不出', async () => {
    const w = mountTab([row('sc-a', 0, CAPS.normalUser)], { canCreate: false })
    await flushPromises()
    expect(sel(w, 'sc-a').exists()).toBe(false)
    expect(del(w).exists()).toBe(false)
    w.unmount()
  })

  it('勾选 → 删除 (N) → 确认一次(红色)→ 逐条删 → 重拉;删掉的出勾选', async () => {
    vi.mocked(confirmAction).mockResolvedValue(true)
    const w = mountTab([row('sc-a'), row('sc-b'), row('sc-c')])
    await flushPromises()
    expect((del(w).element as HTMLButtonElement).disabled).toBe(true)
    expect(del(w).text()).toBe('删除')
    await sel(w, 'sc-a').setValue(true)
    await sel(w, 'sc-b').setValue(true)
    expect(del(w).text()).toBe('删除 (2)')
    expect(del(w).attributes('title')).toBe('删除勾选的 2 个场景')

    const loadsBefore = vi.mocked(composerApi.listProjectScenarios).mock.calls.length
    await del(w).trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(confirmAction).toHaveBeenCalledWith(
      '删除勾选的 2 个场景？其下所有数据集与方案将一并删除，操作不可撤销。',
      '批量删除场景',
      expect.objectContaining({ danger: true }))
    expect(vi.mocked(composerApi.deleteScenario).mock.calls.map((c) => c[0])).toEqual(['sc-a', 'sc-b'])
    expect(vi.mocked(composerApi.listProjectScenarios).mock.calls.length).toBe(loadsBefore + 1)
    expect(checked(w, 'sc-a')).toBe(false)
    expect(checked(w, 'sc-c')).toBe(false)
    w.unmount()
  })

  it('勾选里混有没有删除资格的行:不动它,按钮只数能删的,悬浮与确认文案都点明', async () => {
    vi.mocked(confirmAction).mockResolvedValue(true)
    const w = mountTab([row('sc-a'), row('sc-c', 0, CAPS.normalUser)])
    await flushPromises()
    await sel(w, 'sc-a').setValue(true)
    await sel(w, 'sc-c').setValue(true)
    expect(del(w).text()).toBe('删除 (1)')
    expect(del(w).attributes('title')).toBe('删除勾选的 1 个场景(另有 1 个你没有删除权限,不会动)')
    await del(w).trigger('click')
    await flushPromises()
    expect(vi.mocked(confirmAction).mock.calls[0]![0])
      .toContain('另有 1 个你没有删除权限，不会动。')
    expect(vi.mocked(composerApi.deleteScenario).mock.calls.map((c) => c[0])).toEqual(['sc-a'])
    // 没有资格的那条还在勾选里
    expect(checked(w, 'sc-c')).toBe(true)
    w.unmount()
  })

  it('取消:一条不删、勾选不动', async () => {
    vi.mocked(confirmAction).mockResolvedValue(false)
    const w = mountTab([row('sc-a'), row('sc-b')])
    await flushPromises()
    await sel(w, 'sc-a').setValue(true)
    await del(w).trigger('click')
    await flushPromises()
    expect(composerApi.deleteScenario).not.toHaveBeenCalled()
    expect(checked(w, 'sc-a')).toBe(true)
    w.unmount()
  })

  it('一条删失败:不中断,失败的点名,没删成的留在勾选里', async () => {
    vi.mocked(confirmAction).mockResolvedValue(true)
    const ok = vi.spyOn(toast, 'success').mockImplementation(() => 0)
    const bad = vi.spyOn(toast, 'error').mockImplementation(() => 0)
    vi.mocked(composerApi.deleteScenario).mockImplementation(async (id: string) => {
      if (id === 'sc-b') throw new Error('场景正在执行')
    })
    const w = mountTab([row('sc-a'), row('sc-b')])
    await flushPromises()
    await sel(w, 'sc-a').setValue(true)
    await sel(w, 'sc-b').setValue(true)
    await del(w).trigger('click')
    await flushPromises()
    expect(vi.mocked(composerApi.deleteScenario).mock.calls.map((c) => c[0])).toEqual(['sc-a', 'sc-b'])
    expect(ok).toHaveBeenCalledWith('已删除 1 个场景')
    expect(bad).toHaveBeenCalledWith('批量删除场景失败: 1 个失败：sc-b（场景正在执行）')
    expect(checked(w, 'sc-a')).toBe(false)
    expect(checked(w, 'sc-b')).toBe(true)
    w.unmount()
  })
})
