/**
 * MemberZone — 方案缓存失败态(台账 §3.88 同款③)。
 * 修前 useSuiteSchemes 失败静默返回空:方案名 chip 冒充「裸基线」、单元
 * 设置面板冒充「无方案」。现在读不到时 chip 标「方案读取失败」、面板给
 * 错误行 + 重试(强刷),重试成功后 chip 一并换回来;多行标记读不到时
 * 跳过不猜。模块级缓存按场景 id 区分,各用例用互不相同的 id。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import MemberZone from '@/components/suites/MemberZone.vue'
import * as composerApi from '@/api/scenario-composer'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { SuiteDetail, SuiteMemberItem } from '@/api/suites'

vi.mock('@/api/scenario-composer', () => ({
  listRunSchemes: vi.fn(),
  getDataSet: vi.fn().mockResolvedValue(null),
}))

function memberOf(scenarioId: string, name: string): SuiteMemberItem {
  return {
    scenarioId, name, module: '', visibility: 'private',
    role: 'main', sort: 0, addedAt: null,
  }
}

function detailOf(members: SuiteMemberItem[]): SuiteDetail {
  return {
    suiteId: 1, name: '样例套件', description: '', visibility: 'private',
    projectId: 7, mode: 'aggregate', memberCount: members.length, rev: 1,
    isDraft: false, createdAt: null, updatedAt: null, latestRun: null,
    modeConfig: null, members,
  } as unknown as SuiteDetail
}

function schemeOf(id: string, name: string) {
  return {
    schemeId: id, name, isDefault: true,
    dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
    options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
    repairStatus: 'ready', revision: 1,
  } as never
}

async function mountZone(detail: SuiteDetail) {
  const w = mount(MemberZone, {
    props: { detail, config: { parallel: 1 } as never },
  })
  await flushPromises()
  return w
}

describe('MemberZone — 方案清单读不到(§3.88 同款③)', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('方案读不到:chip 标「方案读取失败」,不冒充「裸基线」', async () => {
    vi.mocked(composerApi.listRunSchemes).mockRejectedValue(new Error('boom'))
    const w = await mountZone(detailOf([memberOf('sc-f1', '成员一')]))

    expect(w.find('[data-testid="suite-member-row-sc-f1"]').text())
      .toContain('方案读取失败')
    expect(w.find('[data-testid="suite-member-row-sc-f1"]').text())
      .not.toContain('裸基线')
    w.unmount()
  })

  it('单元设置:读不到给错误行;重试成功补齐选项并把 chip 换回来', async () => {
    vi.mocked(composerApi.listRunSchemes).mockRejectedValue(new Error('boom'))
    const w = await mountZone(detailOf([memberOf('sc-f2', '成员二')]))

    // 打开单元设置(⋯ → 单元设置…)
    await w.find('[data-testid="suite-member-row-sc-f2"] button.more').trigger('click')
    await w.find('[data-testid="suite-member-row-sc-f2"] .mrow-menu button')
      .trigger('click')
    await flushPromises()
    const err = w.find('[data-testid="suite-unit-scheme-err-sc-f2"]')
    expect(err.exists()).toBe(true)
    expect(err.text()).toContain('方案加载失败')

    // 重试(强刷):成功后面板补齐、错误行消失、chip 从失败态换回默认方案名
    vi.mocked(composerApi.listRunSchemes).mockResolvedValueOnce(
      [schemeOf('sk-1', '方案一')])
    await w.find('[data-testid="suite-unit-scheme-retry-sc-f2"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="suite-unit-scheme-err-sc-f2"]').exists()).toBe(false)
    const opts = w.findAll('[data-testid="suite-unit-settings-sc-f2"] option')
      .map((o) => o.text())
    expect(opts).toEqual(['默认方案', '方案一'])
    // chip 从「方案读取失败」换回正常态(生效方案是默认方案 → 显「默认方案」)
    const rowText = w.find('[data-testid="suite-member-row-sc-f2"]').text()
    expect(rowText).toContain('默认方案')
    expect(rowText).not.toContain('方案读取失败')
    w.unmount()
  })

  it('读得到时照旧:chip 显示默认方案名,设置面板直接出选项', async () => {
    vi.mocked(composerApi.listRunSchemes).mockResolvedValue(
      [schemeOf('sk-1', '方案一')] as never)
    const w = await mountZone(detailOf([memberOf('sc-f3', '成员三')]))

    expect(w.find('[data-testid="suite-member-row-sc-f3"]').text())
      .toContain('默认方案')
    w.unmount()
  })
})

/** ── 晚到响应的请求归属(§3.89 问题二)─────────────────────────────
 *  修前 loadSettings 不校验请求归属:在 A 上重试,随后打开 B 的设置,
 *  A 晚到的失败把已成功的 B 标成「方案加载失败」。 */
function deferredReject<T>(): {
  promise: Promise<T>; resolve: (v: T) => void; reject: (e: unknown) => void
} {
  let resolve!: (v: T) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
  return { promise, resolve, reject }
}

describe('MemberZone — 晚到的失败不串别的成员(§3.89 问题二)', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('A 上重试在途,打开 B 的设置(缓存命中成功);A 晚到的失败不把 B 标失败', async () => {
    const lateA = deferredReject<SchemeV2[]>()
    let aRetryArmed = false
    vi.mocked(composerApi.listRunSchemes).mockImplementation(((sid: string) => {
      if (sid !== 'sc-f4') {
        return Promise.resolve([schemeOf('sk-b', 'B方案')] as never)
      }
      if (aRetryArmed) return lateA.promise
      return Promise.reject(new Error('boom'))     // A 从未读成功,没有缓存可退
    }) as never)

    const w = await mountZone(detailOf([
      memberOf('sc-f4', '成员四'), memberOf('sc-f5', '成员五')]))

    // 打开 A 的设置 → 失败态
    await w.find('[data-testid="suite-member-row-sc-f4"] button.more').trigger('click')
    await w.find('[data-testid="suite-member-row-sc-f4"] .mrow-menu button').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="suite-unit-scheme-err-sc-f4"]').exists()).toBe(true)

    // 重试在途(强刷,绕过缓存)
    aRetryArmed = true
    await w.find('[data-testid="suite-unit-scheme-retry-sc-f4"]').trigger('click')

    // 打开 B 的设置:缓存命中,立即成功
    await w.find('[data-testid="suite-member-row-sc-f5"] button.more').trigger('click')
    await w.find('[data-testid="suite-member-row-sc-f5"] .mrow-menu button').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="suite-unit-scheme-err-sc-f5"]').exists()).toBe(false)
    expect(w.findAll('[data-testid="suite-unit-settings-sc-f5"] option').map((o) => o.text()))
      .toEqual(['默认方案', 'B方案'])

    // A 的晚到失败这时才回来:B 的面板不被标失败、选项还在
    lateA.reject(new Error('late boom'))
    await flushPromises()
    expect(w.find('[data-testid="suite-unit-scheme-err-sc-f5"]').exists()).toBe(false)
    expect(w.findAll('[data-testid="suite-unit-settings-sc-f5"] option').map((o) => o.text()))
      .toEqual(['默认方案', 'B方案'])
    w.unmount()
  })
})

/** ── 数据集晚到的请求归属(§3.90 问题三)───────────────────────────
 *  方案返回后的 datasetOf 循环没有再核对序号:A 等数据集时切到 B
 *  (B 已完整),A 的数据集晚到回来把 B 的数据行选项顶掉。 */
describe('MemberZone — 数据集晚到不串别的成员(§3.90 问题三)', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('A 的数据集晚到,B 已加载完的数据行选项不被替换', async () => {
    const lateDs = deferredReject<{ datasetId: string; name: string; rowCount: number }>()
    vi.mocked(composerApi.listRunSchemes).mockImplementation(((sid: string) => {
      const scheme: Record<string, unknown> = {
        schemeId: sid === 'sc-f6' ? 'sk-a' : 'sk-b',
        name: sid === 'sc-f6' ? 'A方案' : 'B方案',
        isDefault: true,
        dataSetIds: [sid === 'sc-f6' ? 'ds-a' : 'ds-b'],
        dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
        options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
        repairStatus: 'ready', revision: 1,
      }
      return Promise.resolve([scheme] as never)
    }) as never)
    vi.mocked(composerApi.getDataSet).mockImplementation(((id: string) => {
      if (id === 'ds-a') return lateDs.promise
      return Promise.resolve({ datasetId: 'ds-b', name: 'B数据集', rowCount: 2 } as never)
    }) as never)

    // 编排模式(chain)才出「数据行」选择,聚合模式不渲染该下拉
    const detail = detailOf([
      memberOf('sc-f6', '成员六'), memberOf('sc-f7', '成员七')])
    detail.mode = 'chain'
    const w = await mountZone(detail)

    // 打开 A 的设置:方案已返回,数据集在途
    await w.find('[data-testid="suite-member-row-sc-f6"] button.more').trigger('click')
    await w.find('[data-testid="suite-member-row-sc-f6"] .mrow-menu button').trigger('click')
    await flushPromises()

    // 切到 B:方案 + 数据集都齐
    await w.find('[data-testid="suite-member-row-sc-f7"] button.more').trigger('click')
    await w.find('[data-testid="suite-member-row-sc-f7"] .mrow-menu button').trigger('click')
    await flushPromises()
    const rowSel = w.findAll('[data-testid="suite-unit-settings-sc-f7"] select')[1]
    expect(rowSel.findAll('option').map((o) => o.text())).toEqual([
      '裸基线(不带数据集行)', 'B数据集 · 第 0 行', 'B数据集 · 第 1 行',
    ])

    // A 的数据集晚到:B 的数据行选项不被替换
    lateDs.resolve({ datasetId: 'ds-a', name: 'A数据集', rowCount: 1 })
    await flushPromises()
    expect(rowSel.findAll('option').map((o) => o.text())).toEqual([
      '裸基线(不带数据集行)', 'B数据集 · 第 0 行', 'B数据集 · 第 1 行',
    ])
    w.unmount()
  })
})
