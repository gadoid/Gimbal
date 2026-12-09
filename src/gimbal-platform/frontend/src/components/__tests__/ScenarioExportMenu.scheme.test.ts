/**
 * ScenarioExportMenu — 按方案导出(spec §8;阶段④:方案列表迁新 CRUD;
 * 2026-09-22 起形态与场景库行菜单同款:方案平铺为子菜单项)。
 *
 * 方案子项把方案的 overlay({serviceBindings};dataSetIds 有意不带 —
 * spec §7.3 导出是场景级)交给 store.exportJson 物化导出。方案来源 =
 * 开菜单时 listRunSchemes(draft.scenarioId)(V1 sidecar 读侧已下线)。
 * 清单走 useSchemeLists(与场景库行菜单、详情页同一个组合式函数):
 * 加载中 / 加载失败 / 没有方案分得清 —— 读侧失败(非属主 403 等)子菜单
 * 说明「方案加载失败」并可就地重试,不再落「该场景暂无方案」;默认导出
 * 不受影响;晚到的响应按场景归位,不串场景。
 *
 * 建件遵循 UsersCard.test.ts 惯例:ElementPlus 插件 + attachTo
 * document.body,弹层走真实 teleport,以 document.querySelectorAll 检索、
 * 原生 .click() 触发(CaseComposer.run.test.ts 记录过 popper 组件与
 * teleport stub 叠加在 jsdom 递归更新爆表,故不用 teleport stub)。
 * 子菜单同样真实驱动:点 SubTrigger 展开,再检索 teleport 到 body 的
 * 子项 — 与用户手势同路径。
 *
 * store mock 走 importOriginal 展开:保留真实 schemeToOverlay 参与
 * 断言(overlay 无多余键),而非 mock 自证。
 */
import { describe, expect, it, beforeEach, afterEach, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import ScenarioExportMenu from '../ScenarioExportMenu.vue'

const mockStoreRaw = vi.hoisted(() => ({
  draft: null as null | { scenarioId: string | null },
  exportJson: vi.fn().mockResolvedValue(undefined),
  exportYaml: vi.fn().mockResolvedValue(undefined),
  copyJson: vi.fn(),
}))
/** 组件与测试共享的 mock store(组件只读 draft.scenarioId — 方案列表已不
 *  经 draft 携带)。包一层 reactive:测试里换 draft.scenarioId 时,组件上
 *  按它求值的清单跟着换(真实 store 的 draft 是响应式的)。 */
const mockStore = reactive(mockStoreRaw)

vi.mock('@/stores/scenario-draft', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/stores/scenario-draft')>()
  return { ...real, useScenarioDraftStore: () => mockStore }
})

const listRunSchemesMock = vi.hoisted(() => vi.fn())
vi.mock('@/api/scenario-composer', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/scenario-composer')>()
  return { ...real, listRunSchemes: listRunSchemesMock }
})

/** SchemeV2 形状(方案工作台 CRUD wire) */
const schemes = [
  { schemeId: 'rs-001', name: '冒烟-qa1', isDefault: false,
    dataSetSelection: [], injectionEntryIds: [],
    serviceBindings: { 'fin-service': { alias: 'qa1' } },
    stepTo: null, nRuns: 1, parallel: 1, plugins: null, logSub: null },
  { schemeId: 'rs-002', name: '同名方案', isDefault: false,
    dataSetSelection: [], injectionEntryIds: [],
    serviceBindings: { 'fin-service': { alias: 'qa2' } },
    stepTo: null, nRuns: 1, parallel: 1, plugins: null, logSub: null },
  { schemeId: 'rs-003', name: '同名方案', isDefault: false,
    dataSetSelection: [], injectionEntryIds: [],
    serviceBindings: { 'fin-service': { alias: 'qa3' } },
    stepTo: null, nRuns: 2, parallel: 3, plugins: null, logSub: null },
]

/** 可控的取数桩:每次调用挂起一行,测试按场景 id 放行 */
function deferred() {
  const calls: { id: string; resolve: (v: unknown) => void }[] = []
  listRunSchemesMock.mockImplementation(((id: string) =>
    new Promise((resolve) => { calls.push({ id, resolve }) })) as never)
  const release = (id: string, list: unknown) =>
    calls.filter((c) => c.id === id).forEach((c) => c.resolve(list))
  return release
}

function mountMenu() {
  return mount(ScenarioExportMenu, {
    global: {},
    attachTo: document.body,
  })
}

/** 点开菜单(trigger 按钮 @click 触发 listRunSchemes),返回 teleport 到 body
 *  的下拉项 — flushPromises 等异步取数落定后再检索。 */
async function openMenu(w: ReturnType<typeof mountMenu>): Promise<HTMLElement[]> {
  await w.find('.se-trigger').trigger('click')
  await flushPromises()
  return [...document.querySelectorAll('[role=menuitem]')] as HTMLElement[]
}

/** 当前在文档里的菜单项文字(主菜单 + 已展开的子菜单) */
function menuTexts(): string[] {
  return [...document.querySelectorAll('[role=menuitem]')]
    .map((i) => i.textContent?.trim() ?? '')
}

/** 子菜单里的方案项(teleport 到 body),按出现顺序 */
function schemeItems(): HTMLElement[] {
  return [...document.querySelectorAll('[data-testid^="export-scheme-"]')] as HTMLElement[]
}

/** 「重试加载方案」项(加载失败时才在子菜单里) */
function retryButton(): HTMLElement {
  const el = [...document.querySelectorAll('[data-testid="export-sub-retry"]')]
    .find((el): el is HTMLElement => el instanceof HTMLElement)
  if (!el) throw new Error('「重试加载方案」不在文档中')
  return el
}

/** 主菜单里的「按方案导出」子菜单触发器 */
function subTrigger(): HTMLElement {
  const el = [...document.querySelectorAll('[data-testid="export-sub-trigger"]')]
    .find((el): el is HTMLElement => el instanceof HTMLElement)
  if (!el) throw new Error('按方案导出子菜单触发器不在文档中')
  return el
}

/** 展开按方案导出子菜单(主菜单须已开),返回子项(teleport 到 body)。 */
async function openSchemeSub(): Promise<HTMLElement[]> {
  subTrigger().click()
  await flushPromises()
  return schemeItems()
}

beforeEach(() => {
  mockStore.exportJson.mockClear()
  mockStore.exportYaml.mockClear()
  mockStore.copyJson.mockClear()
  mockStore.draft = { scenarioId: 'sc-test' }
  listRunSchemesMock.mockReset()
})

afterEach(() => {
  // jsdom 不跑 transition,卸载时处于开态的下拉 popper 残留在 body —
  // 手工摘除,避免跨测试串到 document.querySelectorAll 的结果里。
  document.body.innerHTML = ''
})

describe('ScenarioExportMenu — 按方案导出(新 CRUD 取数)', () => {
  it('开菜单取 listRunSchemes(scenarioId),子菜单项走 exportJson(overlay)', async () => {
    listRunSchemesMock.mockResolvedValue(schemes)
    const w = mountMenu()
    const items = await openMenu(w)
    expect(listRunSchemesMock).toHaveBeenCalledWith('sc-test')
    // 原三动作仍在(svg 图标让 textContent 带空白,用 includes 断言)
    expect(items.some((i) => i.textContent!.includes('导出 JSON'))).toBe(true)
    // 方案在子菜单里(主菜单只有三动作 + 子菜单触发器,不因方案多而拉长)
    expect(items.filter((i) => i.textContent!.includes('冒烟-qa1'))).toHaveLength(0)

    const subItems = await openSchemeSub()
    const item = subItems.find((i) => i.dataset.testid === 'export-scheme-rs-001')
    expect(item).toBeTruthy()
    item!.click()
    await flushPromises()
    expect(mockStore.exportJson).toHaveBeenCalledTimes(1)
    expect(mockStore.exportJson).toHaveBeenCalledWith({
      serviceBindings: { 'fin-service': { alias: 'qa1' } } })
    w.unmount()
  })

  it('overlay 只带 serviceBindings(dataSetIds 有意不带,导出是场景级);同名方案以 schemeId 区分', async () => {
    listRunSchemesMock.mockResolvedValue(schemes)
    const w = mountMenu()
    await openMenu(w)
    const subItems = await openSchemeSub()
    // 同名方案两个都在,以 schemeId 为键(点 rs-003 拿 qa3,不串到 rs-002)
    expect(subItems.map((i) => i.dataset.testid)).toEqual(
      expect.arrayContaining(['export-scheme-rs-002', 'export-scheme-rs-003']))
    subItems.find((i) => i.dataset.testid === 'export-scheme-rs-003')!.click()
    await flushPromises()
    const overlay = mockStore.exportJson.mock.calls[0][0]
    expect('dataSetIds' in overlay).toBe(false)
    expect(overlay.serviceBindings).toEqual({ 'fin-service': { alias: 'qa3' } })
    w.unmount()
  })

  it('加载中子菜单触发器置灰(点了不展开);取到后列出方案', async () => {
    const release = deferred()
    const w = mountMenu()
    await openMenu(w)
    subTrigger().click()
    await flushPromises()
    expect(document.querySelector('[data-testid="export-sub"]')).toBeNull()

    release('sc-test', schemes)
    await flushPromises()
    expect((await openSchemeSub()).map((i) => i.dataset.testid)).toEqual([
      'export-scheme-rs-001', 'export-scheme-rs-002', 'export-scheme-rs-003'])
    w.unmount()
  })

  it('无方案 → 子菜单落「该场景暂无方案」,导出 JSON 零参调用(行为不变)', async () => {
    listRunSchemesMock.mockResolvedValue([])
    const w = mountMenu()
    const items = await openMenu(w)
    // 主菜单:三动作 + 子菜单触发器(P8 收口:统一导出,单一概念);
    // 子菜单本体给置灰说明而不是消失
    expect(items).toHaveLength(4)
    expect(items.some((i) => i.textContent!.includes('按方案导出'))).toBe(true)

    const subItems = await openSchemeSub()
    expect(subItems).toHaveLength(0)
    expect(menuTexts()).toContain('该场景暂无方案')

    items.find((i) => i.textContent!.includes('导出 JSON'))!.click()
    await flushPromises()
    expect(mockStore.exportJson).toHaveBeenCalledTimes(1)
    expect(mockStore.exportJson.mock.calls[0]).toHaveLength(0) // 无 overlay 参
    w.unmount()
  })

  it('新建未保存场景(草稿没有服务端 id)→ 不取方案,子菜单落「该场景暂无方案」', async () => {
    mockStore.draft = { scenarioId: null }
    const w = mountMenu()
    await openMenu(w)
    expect(listRunSchemesMock).not.toHaveBeenCalled()
    await openSchemeSub()
    expect(menuTexts()).toContain('该场景暂无方案')
    expect(menuTexts()).not.toContain('方案加载失败')
    w.unmount()
  })

  it('listRunSchemes 失败 → 说明「方案加载失败」而不是「暂无方案」;默认导出不受影响', async () => {
    listRunSchemesMock.mockRejectedValue(new Error('Request failed with status code 403'))
    const w = mountMenu()
    const items = await openMenu(w)
    expect(items).toHaveLength(4)
    const subItems = await openSchemeSub()
    expect(subItems).toHaveLength(0)
    expect(menuTexts()).toContain('方案加载失败')
    expect(menuTexts()).toContain('重试加载方案')
    expect(menuTexts()).not.toContain('该场景暂无方案')

    items.find((i) => i.textContent!.includes('导出 JSON'))!.click()
    await flushPromises()
    expect(mockStore.exportJson).toHaveBeenCalledTimes(1)
    expect(mockStore.exportJson.mock.calls[0]).toHaveLength(0) // 无 overlay 参
    w.unmount()
  })

  it('重试不关菜单:仍失败就还是失败说明,成功后方案就地出现、可直接导出', async () => {
    listRunSchemesMock
      .mockRejectedValueOnce(new Error('403'))
      .mockRejectedValueOnce(new Error('500'))
      .mockResolvedValueOnce(schemes)
    const w = mountMenu()
    await openMenu(w)
    await openSchemeSub()

    retryButton().click()
    await flushPromises()
    expect(listRunSchemesMock).toHaveBeenCalledTimes(2)
    expect(menuTexts()).toContain('方案加载失败')

    retryButton().click()
    await flushPromises()
    expect(listRunSchemesMock).toHaveBeenCalledTimes(3)
    expect(menuTexts()).not.toContain('方案加载失败')
    const subItems = schemeItems()
    expect(subItems.map((i) => i.dataset.testid)).toEqual([
      'export-scheme-rs-001', 'export-scheme-rs-002', 'export-scheme-rs-003'])
    subItems[0]!.click()
    await flushPromises()
    expect(mockStore.exportJson).toHaveBeenCalledTimes(1)
    expect(mockStore.exportJson).toHaveBeenCalledWith({
      serviceBindings: { 'fin-service': { alias: 'qa1' } } })
    w.unmount()
  })

  it('换场景之后,上一个场景晚到的清单不写进当前场景的子菜单', async () => {
    const release = deferred()
    const w = mountMenu()
    mockStore.draft = { scenarioId: 'sc-a' }
    await w.find('.se-trigger').trigger('click')            // A:挂起
    mockStore.draft = { scenarioId: 'sc-b' }
    await w.find('.se-trigger').trigger('click')            // B:再点触发器(菜单被切换关)
    await w.find('.se-trigger').trigger('click')            // B:重新打开
    release('sc-b', [schemes[0]])
    await flushPromises()
    expect((await openSchemeSub()).map((i) => i.dataset.testid)).toEqual(['export-scheme-rs-001'])

    release('sc-a', [schemes[1], schemes[2]])               // A 的慢响应这时才到
    await flushPromises()
    expect(schemeItems().map((i) => i.dataset.testid)).toEqual(['export-scheme-rs-001'])
    w.unmount()
  })
})
