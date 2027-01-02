/**
 * SuitesModule — 三类项目共用的场景集列表。外显按钮与 ⋯ 菜单只随后端下发的
 * 行级能力位变(组件不按 kind 判权);外显过的动作不进 ⋯;运行先过预检;
 * 资源态(空成员 / 草稿)由行字段在前端禁用并说明原因,能力位不删项。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises, DOMWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import SuitesModule from '@/components/project/modules/SuitesModule.vue'
import SuiteRunPreflight from '@/components/suites/SuiteRunPreflight.vue'
import * as suitesApi from '@/api/suites'
import { confirmAction } from '@/utils/confirmAction'
import { toast } from '@/utils/toast'
import type { ProjectContext } from '@/api/projects'
import type { SuiteCapabilities, SuiteSummary } from '@/api/suites'

vi.mock('@/api/suites', () => ({
  listProjectSuites: vi.fn(),
  listSuites: vi.fn(),
  createProjectSuite: vi.fn(),
  createSuite: vi.fn(),
  patchSuite: vi.fn(),
  deleteSuite: vi.fn(),
  runSuite: vi.fn(),
  forkPublicSuite: vi.fn(),
  validateSuite: vi.fn(),
  postSuitePublish: vi.fn(),
  deleteSuitePublish: vi.fn(),
  suiteErrDetail: vi.fn((e: unknown) => {
    const resp = (e as { response?: { data?: unknown } })?.response
    return (resp?.data as Record<string, unknown> | undefined) ?? null
  }),
}))
// 预检弹窗开窗会拉项目上下文(执行配置的工作选择同步,第三轮 P1-01):
// jsdom 里没有服务端,不 mock 这一条 axios 请求会永不返回 —— execSynced
// 停在 false、发起按钮禁用。ctxOf 的上下文按项目 id 回给同款形状。
vi.mock('@/api/projects', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/projects')>()
  return {
    ...actual,
    getProjectContext: vi.fn(async (id: number) => ({
      id, uid: `pc-${id}`, kind: 'normal', name: '项目', isDefault: false,
      status: 'active', capabilities: {}, effectivePermissions: {},
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    }) as ProjectContext),
  }
})
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn().mockResolvedValue(true),
  promptAction: vi.fn().mockResolvedValue(null),
}))

/** 行级能力位夹具(与后端 tests/test_row_caps.py EXPECTED 同表) */
const CAPS = {
  privateOwner: {
    edit: true, run: true, copy: true, share: true, promote: true, publish: true,
    unpublish: false, transfer: false, delete: true,
  },
  normalPadmin: {
    edit: true, run: true, copy: true, share: false, promote: false, publish: true,
    unpublish: false, transfer: false, delete: true,
  },
  publicReader: {
    edit: false, run: false, copy: true, share: false, promote: false, publish: false,
    unpublish: false, transfer: false, delete: false,
  },
  publicMaintainer: {
    edit: false, run: false, copy: true, share: false, promote: false, publish: false,
    unpublish: true, transfer: true, delete: false,
  },
  archivedWriter: {
    edit: false, run: false, copy: true, share: false, promote: false, publish: false,
    unpublish: false, transfer: false, delete: false,
  },
} satisfies Record<string, SuiteCapabilities>

function suiteItem(
  over: Partial<SuiteSummary> = {}, caps: SuiteCapabilities = CAPS.privateOwner,
): SuiteSummary {
  return {
    suiteId: 9, name: '冒烟集', description: '上线前', visibility: 'private',
    mode: 'aggregate', memberCount: 5, rev: 3, isDraft: false,
    createdAt: null, updatedAt: null, latestRun: null,
    capabilities: caps, hasPublicCopy: false,
    ...over,
  }
}

function ctxOf(
  kind: 'private' | 'normal' | 'public',
  extraPerms: Record<string, boolean> = {},
): ProjectContext {
  return {
    id: 5, uid: 'pc-5', kind, name: '项目', isDefault: kind === 'private',
    status: 'active',
    effectivePermissions: {
      'content.create': kind !== 'public',
      'content.write': kind !== 'public',
      'promotion.request': kind === 'normal',
      ...extraPerms,
    },
    capabilities: {}, configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
  }
}

const stubs = {
  // 菜单原语内联渲染(不 teleport),菜单项直接在本组件树里检索
  DropdownMenu: { template: '<div><slot /></div>' },
  DropdownMenuTrigger: { template: '<button><slot /></button>' },
  DropdownMenuContent: { template: '<div><slot /></div>' },
  DropdownMenuItem: { template: '<div><slot /></div>' },
  DropdownMenuSeparator: { template: '<hr/>' },
  DropdownMenuSub: { template: '<div><slot /></div>' },
  DropdownMenuSubTrigger: { template: '<div><slot /></div>' },
  DropdownMenuSubContent: { template: '<div><slot /></div>' },
  ShareDialog: {
    props: ['open', 'resource'],
    template: '<div v-if="open" data-testid="share-stub">{{ resource?.name }}</div>',
  },
  PromotionDialog: {
    props: ['open', 'kind', 'sourceId', 'sourceName', 'targetProjectId', 'targetProjectName'],
    template: '<div v-if="open" data-testid="promo-stub" :data-tpid="targetProjectId ?? \'\'" :data-tname="targetProjectName ?? \'\'">{{ kind }}:{{ sourceName }}</div>',
  },
  ImportFromSpaceDialog: {
    props: ['open', 'kind'],
    emits: ['close', 'select'],
    template: '<button v-if="open" data-testid="import-space-stub" @click="$emit(\'select\', \'88\', \'私有套件\')" />',
  },
  CopyTargetDialog: {
    props: ['open', 'kind', 'sourceName', 'sourceProjectId'],
    emits: ['close', 'confirm'],
    template: '<button v-if="open" data-testid="copy-stub" :data-src="sourceName" @click="$emit(\'confirm\', 20, null)" />',
  },
  TransferMaintenanceDialog: {
    props: ['open', 'resource', 'resourceId', 'resourceName'],
    emits: ['close', 'done'],
    template: '<div v-if="open" data-testid="transfer-stub" :data-res="resource" :data-rid="resourceId" />',
  },
}

async function mountModule(
  rows: SuiteSummary[],
  kind: 'private' | 'normal' | 'public' = 'private',
  extraPerms: Record<string, boolean> = {},
) {
  setActivePinia(createPinia())
  vi.mocked(suitesApi.listProjectSuites).mockResolvedValue(
    { items: rows, total: rows.length, page: 1, pageSize: 12 } as never)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/projects/:id/suites', component: { template: '<div/>' } },
      { path: '/suites/:id', component: { template: '<div/>' } },
      { path: '/suites/:id/compose', component: { template: '<div/>' } },
      { path: '/executions', component: { template: '<div/>' } },
    ],
  })
  const push = vi.spyOn(router, 'push')
  // attachTo body:预检弹窗 teleport 目标(document 检索,Suites.test 同款惯例)
  const w = mount(SuitesModule, {
    props: { context: ctxOf(kind, extraPerms) },
    attachTo: document.body,
    global: { plugins: [router], stubs },
  })
  await flushPromises()
  return { w, push }
}
type Mounted = Awaited<ReturnType<typeof mountModule>>

/** 打开某行的 ⋯ 菜单 → 当前渲染的菜单项 key 集。菜单项由原语桩内联渲染为
 *  div;卡片本体(article)与卡片自身按钮(button)不算菜单项。 */
async function menuKeys(w: Mounted['w'], id = 9): Promise<string[]> {
  await w.find(`[data-testid="prj-suite-more-${id}"]`).trigger('click')
  await flushPromises()
  return w.findAll('[data-testid^="prj-suite-"]')
    .filter((e) => e.element.tagName === 'DIV' && e.attributes('data-testid')!.endsWith(`-${id}`))
    .map((t) => t.attributes('data-testid')!.slice('prj-suite-'.length, -(`-${id}`).length))
}
const menuItem = (w: Mounted['w'], key: string, id = 9) =>
  w.find(`[data-testid="prj-suite-${key}-${id}"]`)
const body = (selector: string) =>
  new DOMWrapper(document.querySelector(selector) as HTMLElement)

beforeEach(() => {
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

describe('SuitesModule — 外显按钮与 ⋯ 菜单按能力位', () => {
  it('可运行行:「运行前检查…」与「查看」外显,⋯ 不再重复给;菜单 = 编排 / 重命名 / 复制 / 分享 / 加入项目 / 发布 / 删除', async () => {
    const { w } = await mountModule([suiteItem()])
    const run = w.find('[data-testid="prj-suite-run-9"]')
    expect(run.exists()).toBe(true)
    expect(run.text()).toBe('▶ 运行前检查…')
    expect(w.find('button[data-testid="prj-suite-copy-9"]').exists()).toBe(false)
    expect(w.find('[data-testid="suites-public-note"]').exists()).toBe(false)
    // 「查看 / 管理」与「执行」已外显:菜单里不再有同一件事
    expect(await menuKeys(w)).toEqual([
      'edit', 'rename', 'copy', 'share', 'promote', 'publish', 'delete'])
    w.unmount()
  })

  it('不可运行行(公共读者 / 归档):复制外显「复制…」、执行不在;菜单无剩余动作就不渲染 ⋯', async () => {
    const pub = await mountModule([suiteItem({}, CAPS.publicReader)], 'public')
    expect(pub.w.find('[data-testid="prj-suite-run-9"]').exists()).toBe(false)
    expect(pub.w.find('button[data-testid="prj-suite-copy-9"]').text()).toBe('复制…')
    // 目标在弹窗里选(本项目 / 我的空间 / 协作项目),悬浮说明讲清楚
    expect(pub.w.find('button[data-testid="prj-suite-copy-9"]').attributes('title'))
      .toContain('目标项目')
    expect(pub.w.find('[data-testid="suites-public-note"]').text())
      .toContain('复制到自己的空间或项目后即可编辑与运行')
    // 「查看」外显、复制外显:⋯ 一项不剩 → 不渲染空菜单
    expect(pub.w.find('[data-testid="prj-suite-more-9"]').exists()).toBe(false)
    pub.w.unmount()

    // 公共副本维护者:复制外显,菜单 = 下架 + 转移维护者(「查看」不再重复)
    const maint = await mountModule([suiteItem({}, CAPS.publicMaintainer)], 'public')
    expect(await menuKeys(maint.w)).toEqual(['unpublish', 'transfer'])
    await menuItem(maint.w, 'transfer').trigger('click')
    await flushPromises()
    const tStub = maint.w.find('[data-testid="transfer-stub"]')
    expect(tStub.exists()).toBe(true)
    expect(tStub.attributes('data-res')).toBe('suites')
    expect(tStub.attributes('data-rid')).toBe('9')
    maint.w.unmount()

    // 归档(协作项目):执行 / 编辑 / 发布 / 分享全关,复制保留(文案不随 kind 变)
    const arch = await mountModule([suiteItem({}, CAPS.archivedWriter)], 'private')
    expect(arch.w.find('[data-testid="prj-suite-run-9"]').exists()).toBe(false)
    expect(arch.w.find('button[data-testid="prj-suite-copy-9"]').text()).toBe('复制…')
    expect(arch.w.find('[data-testid="prj-suite-more-9"]').exists()).toBe(false)
    arch.w.unmount()
  })

  it('运行入口三态:可运行 → 外显可点、菜单不重复;空集 → 外显置灰、菜单里也没有绕过的入口;只读 → 两处都没有', async () => {
    vi.mocked(suitesApi.validateSuite).mockResolvedValue({
      ok: true, mode: 'aggregate', unitCount: 2, estimatedRuns: 2,
      runCap: 1000, gates: 0, degraded: false, inFlight: null, items: [],
    })
    // 可运行:文案说清先过预检;点外显按钮开预检(不直接发起)
    const live = await mountModule([suiteItem({ memberCount: 2 })])
    const run = live.w.find('[data-testid="prj-suite-run-9"]')
    expect(run.attributes('disabled')).toBeUndefined()
    expect(run.attributes('title')).toContain('确认后再发起执行')
    expect(await menuKeys(live.w)).not.toContain('run')
    await run.trigger('click')
    await flushPromises()
    expect(suitesApi.validateSuite).toHaveBeenCalledWith(9, undefined, undefined, undefined, undefined)
    expect(suitesApi.runSuite).not.toHaveBeenCalled()
    live.w.unmount()

    // 空场景集:外显置灰并说明;菜单里没有运行项(不会出现「按钮点不动、菜单却能开预检」)
    const empty = await mountModule([suiteItem({ memberCount: 0 })])
    const dead = empty.w.find('[data-testid="prj-suite-run-9"]')
    expect(dead.attributes('disabled')).toBeDefined()
    expect(dead.attributes('title')).toBe('空场景集无可执行成员')
    expect(await menuKeys(empty.w)).not.toContain('run')
    empty.w.unmount()

    // 只读成员(不可运行):外显与菜单都不给运行
    const readOnly = await mountModule(
      [suiteItem({}, { ...CAPS.normalPadmin, run: false, edit: false })], 'normal')
    expect(readOnly.w.find('[data-testid="prj-suite-run-9"]').exists()).toBe(false)
    expect(await menuKeys(readOnly.w)).not.toContain('run')
    readOnly.w.unmount()
  })

  it('外显复制开目标选择弹窗,确认后带目标调 forkPublicSuite 并进副本;菜单「进入画布编排」跳 compose', async () => {
    vi.mocked(suitesApi.forkPublicSuite).mockResolvedValue(
      { suiteId: 12, suiteName: '冒烟集 (副本)', memberCount: 5, mode: 'aggregate' })
    const pub = await mountModule([suiteItem({}, CAPS.publicReader)], 'public')
    await pub.w.find('button[data-testid="prj-suite-copy-9"]').trigger('click')
    await flushPromises()
    await pub.w.find('[data-testid="copy-stub"]').trigger('click')
    await flushPromises()
    expect(suitesApi.forkPublicSuite).toHaveBeenCalledWith(9, 20)
    expect(pub.push).toHaveBeenCalledWith('/suites/12')
    pub.w.unmount()

    const own = await mountModule([suiteItem()])
    await menuKeys(own.w)
    await menuItem(own.w, 'edit').trigger('click')
    await flushPromises()
    expect(own.push).toHaveBeenCalledWith('/suites/9/compose')
    own.w.unmount()
  })

  it('草稿:分享 / 引入项目 / 发布在菜单里置灰并说明原因(资源约束不删项)', async () => {
    const { w } = await mountModule(
      [suiteItem({ isDraft: true, memberCount: 0 }, CAPS.privateOwner)], 'private')
    const keys = await menuKeys(w)
    expect(keys).toContain('share')
    expect(keys).toContain('promote')
    expect(keys).toContain('publish')
    expect(menuItem(w, 'share').attributes('disabled')).toBe('true')
    expect(menuItem(w, 'share').attributes('title')).toContain('草稿不可分享')
    expect(menuItem(w, 'promote').attributes('disabled')).toBe('true')
    expect(menuItem(w, 'promote').attributes('title')).toContain('草稿不可引入项目')
    expect(menuItem(w, 'publish').attributes('disabled')).toBe('true')
    expect(menuItem(w, 'publish').attributes('title')).toContain('草稿不可发布')
    w.unmount()
  })

  it('项目侧「从我的空间引入…」:仅协作项目且有 promotion.request 时显示,选源后固定目标', async () => {
    const priv = await mountModule([suiteItem()], 'private')
    expect(priv.w.find('[data-testid="prj-suite-import-space"]').exists()).toBe(false)
    priv.w.unmount()

    const ro = await mountModule([suiteItem()], 'normal', { 'promotion.request': false })
    expect(ro.w.find('[data-testid="prj-suite-import-space"]').exists()).toBe(false)
    ro.w.unmount()

    const norm = await mountModule([suiteItem()], 'normal')
    await norm.w.find('[data-testid="prj-suite-import-space"]').trigger('click')
    await flushPromises()
    await norm.w.find('[data-testid="import-space-stub"]').trigger('click')
    await flushPromises()
    const promo = norm.w.find('[data-testid="promo-stub"]')
    expect(promo.text()).toBe('suite:私有套件')
    expect(promo.attributes('data-tpid')).toBe('5')
    expect(promo.attributes('data-tname')).toBe('项目')
    norm.w.unmount()
  })

  it('能力位缺失(旧回包)= 只读:只有外显的「查看」,⋯ 里一项不剩就不渲染', async () => {
    const { w } = await mountModule([{ ...suiteItem(), capabilities: undefined }])
    expect(w.find('[data-testid="prj-suite-run-9"]').exists()).toBe(false)
    expect(w.find('button[data-testid="prj-suite-copy-9"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-suite-view-9"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-suite-more-9"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('SuitesModule — 只有卡片一种形态', () => {
  it('工具条上没有「卡片 / 列表」切换(2026-12-09 拍板):场景集恒为卡片网格', async () => {
    const { w } = await mountModule([suiteItem()])
    // 此前的「列表」只是同一张卡片排成一列,名不副实 —— 切换与单列样式一并去掉
    expect(w.find('[data-testid="prj-suite-view-toggle"]').exists()).toBe(false)
    expect(w.find('.suite-grid').exists()).toBe(true)
    expect(w.find('.suite-list').exists()).toBe(false)
    expect(w.find('.slib-toolbar').text()).not.toContain('列表')
    // 工具条上其余的东西照旧
    expect(w.find('[data-testid="prj-suite-mode-filter"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-suite-q"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-suite-9"]').exists()).toBe(true)
    w.unmount()
  })
})

describe('SuitesModule — 动作', () => {
  it('执行先过预检:切项目凭证按项目口径 validate,确认后带凭证来源发起', async () => {
    vi.mocked(suitesApi.validateSuite).mockResolvedValue({
      ok: true, mode: 'aggregate', unitCount: 5, estimatedRuns: 5,
      runCap: 1000, gates: 0, degraded: false, inFlight: null, items: [],
      // P1-07(复评):聚合与编排统一口径 —— 预检回包必须带 launch 凭据
      // 才可发起(回包无 launch = 旧后端,新版前端禁用发起)
      launch: { inputCredential: 'A.sig', suiteRev: 1 },
    })
    vi.mocked(suitesApi.runSuite).mockResolvedValue(
      { batchId: 3, started: [{ executionId: 1 }], skipped: [] } as never)
    // 项目凭证只存在于协作项目(第六轮 P2-02:私有空间列表页不再出凭证
    // 选择 —— 本用例的「切项目凭证」走协作项目镜头)
    const { w, push } = await mountModule([suiteItem({}, CAPS.normalPadmin)], 'normal')
    await w.find('[data-testid="prj-suite-run-9"]').trigger('click')
    await flushPromises()
    // 默认个人凭证:validate 不带参(与后端缺省同义)
    expect(suitesApi.validateSuite).toHaveBeenCalledWith(9, undefined, undefined, undefined, undefined)
    expect(suitesApi.runSuite).not.toHaveBeenCalled()
    expect(document.body.querySelector('[data-testid="suite-preflight-summary"]')?.textContent)
      .toContain('5 个单元')

    await body('[data-testid="pf-cred-source"]').setValue('project')
    await flushPromises()
    expect(suitesApi.validateSuite).toHaveBeenLastCalledWith(9, 'project', undefined, undefined, undefined)
    await body('[data-testid="suite-preflight-run"]').trigger('click')
    await flushPromises()
    expect(suitesApi.runSuite).toHaveBeenCalledWith(9, { credentialSource: 'project' }, { inputCredential: 'A.sig', suiteRev: 1 })
    expect(push).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('预检交回逐单元的临时调整:随发起带上同一个键(第五步 5-4);空表不带键', async () => {
    vi.mocked(suitesApi.validateSuite).mockResolvedValue({
      ok: true, mode: 'compose', unitCount: 2, estimatedRuns: 2,
      runCap: 1000, gates: 0, degraded: false, inFlight: null, items: [],
    })
    vi.mocked(suitesApi.runSuite).mockResolvedValue(
      { executionId: 5, batchId: 'suite-9-x', mode: 'compose', units: 2, estimatedRuns: 2 } as never)
    const { w } = await mountModule([suiteItem()])
    await w.find('[data-testid="prj-suite-run-9"]').trigger('click')
    await flushPromises()
    // 界面一侧的补齐 / 临时调整在 SuiteRunPreflight.units 用例里;这里只验交接:
    // 弹窗的 run 事件带什么,发起请求就带什么
    const ov = { a: [{ key: 'maker', service: 'svc', identity: 't1' }] }
    w.findComponent(SuiteRunPreflight).vm.$emit('run', 'personal', ov)
    await flushPromises()
    expect(suitesApi.runSuite)
      .toHaveBeenCalledWith(9, { credentialSource: 'personal', participantOverrides: ov }, undefined)
    vi.mocked(suitesApi.runSuite).mockClear()
    w.findComponent(SuiteRunPreflight).vm.$emit('run', 'personal', {})
    await flushPromises()
    expect(suitesApi.runSuite).toHaveBeenCalledWith(9, { credentialSource: 'personal' }, undefined)
    w.unmount()
  })

  it('空场景集:执行按钮置灰并说明;不弹预检', async () => {
    const { w } = await mountModule([suiteItem({ memberCount: 0 })])
    const run = w.find('[data-testid="prj-suite-run-9"]')
    expect((run.element as HTMLButtonElement).disabled).toBe(true)
    expect(run.attributes('title')).toContain('空场景集')
    await run.trigger('click')
    await flushPromises()
    expect(suitesApi.validateSuite).not.toHaveBeenCalled()
    w.unmount()
  })

  /** 第六轮 P2-02:私有空间列表页不显「项目凭证」选项(后端能力矩阵
   *  kind=private 无项目凭证池),执行配置上下文仍按真实归属贯通 ——
   *  修前列表页只传一个 projectId 两用,私有空间被当协作项目。 */
  it('私有空间列表页:凭证选择不出,执行配置上下文按归属传(第六轮 P2-02)', async () => {
    vi.mocked(suitesApi.validateSuite).mockResolvedValue({
      ok: true, mode: 'aggregate', unitCount: 5, estimatedRuns: 5,
      runCap: 1000, gates: 0, degraded: false, inFlight: null, items: [],
      // P1-07(复评):聚合与编排统一口径 —— 预检回包必须带 launch 凭据
      // 才可发起(回包无 launch = 旧后端,新版前端禁用发起)
      launch: { inputCredential: 'A.sig', suiteRev: 1 },
    })
    const { w } = await mountModule([suiteItem()], 'private')
    await w.find('[data-testid="prj-suite-run-9"]').trigger('click')
    await flushPromises()
    // 凭证来源选择不出(私有空间无项目凭证池)
    expect(document.body.querySelector('[data-testid="pf-cred-source"]')).toBeNull()
    // 弹窗收到的工作选择上下文仍是归属项目 5(私有空间也有工作选择)
    const pf = w.findComponent(SuiteRunPreflight)
    expect(pf.props('projectId')).toBeNull()
    expect(pf.props('execProjectId')).toBe(5)
    w.unmount()
  })

  /** 协作项目列表页:凭证资格与执行配置同项目(双 prop 退化为单值,
   *  与既有「切项目凭证」用例互补的那一面)。 */
  it('协作项目列表页:凭证资格与执行配置都指本项目', async () => {
    vi.mocked(suitesApi.validateSuite).mockResolvedValue({
      ok: true, mode: 'aggregate', unitCount: 5, estimatedRuns: 5,
      runCap: 1000, gates: 0, degraded: false, inFlight: null, items: [],
      // P1-07(复评):聚合与编排统一口径 —— 预检回包必须带 launch 凭据
      // 才可发起(回包无 launch = 旧后端,新版前端禁用发起)
      launch: { inputCredential: 'A.sig', suiteRev: 1 },
    })
    const { w } = await mountModule([suiteItem({}, CAPS.normalPadmin)], 'normal')
    await w.find('[data-testid="prj-suite-run-9"]').trigger('click')
    await flushPromises()
    const pf = w.findComponent(SuiteRunPreflight)
    expect(pf.props('projectId')).toBe(5)
    expect(pf.props('execProjectId')).toBe(5)
    w.unmount()
  })

  it('菜单删除:红色确认后 deleteSuite 并重拉列表', async () => {
    const { w } = await mountModule([suiteItem()])
    vi.mocked(suitesApi.deleteSuite).mockResolvedValue(undefined as never)
    await menuKeys(w)
    await menuItem(w, 'delete').trigger('click')
    await flushPromises()
    expect(suitesApi.deleteSuite).toHaveBeenCalledWith(9)
    // 不可恢复的删除 → 红色确认(确认强度两档,梳理稿修改 7)
    expect(confirmAction).toHaveBeenCalledWith(
      expect.any(String), '删除场景集', expect.objectContaining({ danger: true }))
    expect(suitesApi.listProjectSuites).toHaveBeenCalledTimes(2)
    w.unmount()
  })

  it('发布遇成员未发布:点名待发布成员,不报泛化错误', async () => {
    vi.mocked(suitesApi.postSuitePublish).mockRejectedValue(Object.assign(
      new Error('成员场景未发布'), { response: { status: 422, data: {
        code: 'suite_member_not_public', message: '成员场景未发布',
        pendingMembers: ['登录'], pending: ['sc-login'],
      } } }))
    const { toast } = await import('@/utils/toast')
    const { w } = await mountModule([suiteItem()])
    await menuKeys(w)
    await menuItem(w, 'publish').trigger('click')
    await flushPromises()
    expect(suitesApi.postSuitePublish).toHaveBeenCalledWith(9)
    expect(toast.error).toHaveBeenCalledTimes(1)
    expect(vi.mocked(toast.error).mock.calls[0][0]).toContain('登录')
    w.unmount()
  })

  it('分享 / 加入项目打开弹窗并带目标', async () => {
    const first = await mountModule([suiteItem()])
    await menuKeys(first.w)
    await menuItem(first.w, 'share').trigger('click')
    await flushPromises()
    expect(first.w.find('[data-testid="share-stub"]').text()).toBe('冒烟集')
    first.w.unmount()

    const second = await mountModule([suiteItem()])
    await menuKeys(second.w)
    await menuItem(second.w, 'promote').trigger('click')
    await flushPromises()
    expect(second.w.find('[data-testid="promo-stub"]').text()).toBe('suite:冒烟集')
    second.w.unmount()
  })

  it('列表加载失败给重试;重试成功上屏', async () => {
    vi.mocked(suitesApi.listProjectSuites).mockRejectedValueOnce(new Error('network'))
    const { w } = await mountModule([suiteItem()])
    expect(w.text()).toContain('加载失败')
    vi.mocked(suitesApi.listProjectSuites).mockResolvedValue(
      { items: [suiteItem()], total: 1, page: 1, pageSize: 12 } as never)
    const retry = w.findAll('button').find((b) => b.text() === '重试')!
    await retry.trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="prj-suite-9"]').exists()).toBe(true)
    w.unmount()
  })
})

describe('SuitesModule — 批量删除(梳理稿新增 9,只做批量删除)', () => {
  beforeEach(() => {
    vi.mocked(suitesApi.deleteSuite).mockResolvedValue(undefined as never)
  })

  const del = (w: Mounted['w']) => w.find('[data-testid="prj-suite-batch-del"]')
  const sel = (w: Mounted['w'], id: number) => w.find(`[data-testid="prj-suite-select-${id}"]`)
  const selPage = (w: Mounted['w']) => w.find('[data-testid="prj-suite-select-page"]')
  const checked = (w: Mounted['w'], id: number) =>
    (sel(w, id).element as HTMLInputElement).checked

  it('有能删的卡片才出勾选、「全选本页」与「删除」;行都不能删时三样都不出', async () => {
    const a = await mountModule([suiteItem()])
    expect(sel(a.w, 9).exists()).toBe(true)
    expect(selPage(a.w).exists()).toBe(true)
    expect(del(a.w).exists()).toBe(true)
    a.w.unmount()
    const b = await mountModule([suiteItem({ capabilities: CAPS.publicReader })])
    expect(sel(b.w, 9).exists()).toBe(false)
    expect(selPage(b.w).exists()).toBe(false)
    expect(del(b.w).exists()).toBe(false)
    b.w.unmount()
  })

  it('点卡片上的勾选不打开场景集;勾选后「删除 (N)」可点', async () => {
    const { w, push } = await mountModule([
      suiteItem(), suiteItem({ suiteId: 10, name: '回归集' }),
    ])
    expect((del(w).element as HTMLButtonElement).disabled).toBe(true)
    await sel(w, 9).trigger('click')
    expect(checked(w, 9)).toBe(true)
    expect(del(w).text()).toBe('删除 (1)')
    expect(push).not.toHaveBeenCalled()
    w.unmount()
  })

  it('全选本页:只勾当前页的卡片;换筛选重新取数后勾选清空', async () => {
    const { w } = await mountModule([
      suiteItem(), suiteItem({ suiteId: 10, name: '回归集' }),
    ])
    await selPage(w).setValue(true)
    expect(checked(w, 9)).toBe(true)
    expect(checked(w, 10)).toBe(true)
    expect(del(w).text()).toBe('删除 (2)')
    // 服务端分页:看不到的卡片核不了能力位,重新取数即清勾选
    await w.find('[data-testid="prj-suite-filter-chain"]').trigger('click')
    await flushPromises()
    expect(checked(w, 9)).toBe(false)
    expect(del(w).text()).toBe('删除')
    w.unmount()
  })

  it('勾选 → 删除 (N) → 确认一次(红色)→ 逐条删 → 重拉;没有删除资格的不动', async () => {
    const { w } = await mountModule([
      suiteItem({ suiteId: 9, name: '冒烟集' }),
      suiteItem({ suiteId: 10, name: '回归集' }),
      suiteItem({ suiteId: 11, name: '巡检集', capabilities: CAPS.publicReader }),
    ])
    await sel(w, 9).setValue(true)
    await sel(w, 10).setValue(true)
    await sel(w, 11).setValue(true)
    expect(del(w).text()).toBe('删除 (2)')
    expect(del(w).attributes('title')).toBe('删除勾选的 2 个场景集(另有 1 个你没有删除权限,不会动)')

    const loadsBefore = vi.mocked(suitesApi.listProjectSuites).mock.calls.length
    await del(w).trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(confirmAction).toHaveBeenCalledWith(
      '删除勾选的 2 个场景集？成员场景不受影响，操作不可撤销。另有 1 个你没有删除权限，不会动。',
      '批量删除场景集',
      expect.objectContaining({ danger: true }))
    expect(vi.mocked(suitesApi.deleteSuite).mock.calls.map((c) => c[0])).toEqual([9, 10])
    expect(vi.mocked(suitesApi.listProjectSuites).mock.calls.length).toBe(loadsBefore + 1)
    expect(checked(w, 9)).toBe(false)
    // 没有资格的那张还在勾选里
    expect(checked(w, 11)).toBe(true)
    w.unmount()
  })

  it('取消:一条不删、勾选不动', async () => {
    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    const { w } = await mountModule([suiteItem()])
    await sel(w, 9).setValue(true)
    await del(w).trigger('click')
    await flushPromises()
    expect(suitesApi.deleteSuite).not.toHaveBeenCalled()
    expect(checked(w, 9)).toBe(true)
    w.unmount()
  })

  it('一条删失败:不中断,失败的点名;没删成的留在勾选里', async () => {
    vi.mocked(suitesApi.deleteSuite).mockImplementation((id: number) =>
      (id === 10 ? Promise.reject(new Error('成员场景正在执行')) : Promise.resolve(undefined)))
    const { w } = await mountModule([
      suiteItem({ suiteId: 9, name: '冒烟集' }),
      suiteItem({ suiteId: 10, name: '回归集' }),
    ])
    await sel(w, 9).setValue(true)
    await sel(w, 10).setValue(true)
    await del(w).trigger('click')
    await flushPromises()
    expect(vi.mocked(suitesApi.deleteSuite).mock.calls.map((c) => c[0])).toEqual([9, 10])
    expect(toast.success).toHaveBeenCalledWith('已删除 1 个场景集')
    expect(toast.error).toHaveBeenCalledWith('批量删除场景集失败: 1 个失败：回归集（成员场景正在执行）')
    expect(checked(w, 9)).toBe(false)
    expect(checked(w, 10)).toBe(true)
    w.unmount()
  })
})
