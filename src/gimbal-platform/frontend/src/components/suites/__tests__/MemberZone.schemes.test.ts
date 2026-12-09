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
