/**
 * useSuiteSchemes — 失败语义(台账 §3.88 同款③)。
 * 修前「失败静默返回空」:消费方把「读不到」当「无方案」算(单元设置、
 * 多行标记、方案名 chip)。现在 null = 读不到(失败且无旧缓存可退),
 * 空数组 = 真没有方案,两者分开;失败但有旧缓存 → 沿用旧值。
 * 缓存是模块级的,各用例用互不相同的场景 id 避免串档。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { useSuiteSchemes } from '@/composables/useSuiteSchemes'
import { listRunSchemes, getDataSet } from '@/api/scenario-composer'
import type { SchemeV2 } from '@/api/scenario-composer'

vi.mock('@/api/scenario-composer', () => ({
  listRunSchemes: vi.fn(),
  getDataSet: vi.fn(),
}))

function schemeOf(id: string): SchemeV2 {
  return {
    schemeId: id, name: `方案${id}`, isDefault: false,
    dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
    options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
    repairStatus: 'ready', revision: 1,
  } as unknown as SchemeV2
}

describe('useSuiteSchemes — 失败语义(null = 读不到,空数组 = 真没有)', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('成功后走缓存;force 强刷重取', async () => {
    vi.mocked(listRunSchemes).mockResolvedValue([schemeOf('s1')])
    const { schemesOf } = useSuiteSchemes()

    expect(await schemesOf('sc-t1')).toHaveLength(1)
    await schemesOf('sc-t1')
    expect(vi.mocked(listRunSchemes)).toHaveBeenCalledTimes(1)   // 第二次走缓存

    await schemesOf('sc-t1', true)
    expect(vi.mocked(listRunSchemes)).toHaveBeenCalledTimes(2)   // force 绕过缓存
  })

  it('失败且无旧缓存 → null;空数组照常直通,两者分开', async () => {
    vi.mocked(listRunSchemes).mockRejectedValueOnce(new Error('boom'))
    const { schemesOf } = useSuiteSchemes()

    expect(await schemesOf('sc-t2')).toBeNull()                  // 读不到

    vi.mocked(listRunSchemes).mockResolvedValueOnce([])
    expect(await schemesOf('sc-t3')).toEqual([])                 // 真没有方案
  })

  it('失败但有旧缓存 → 沿用旧值(缓存的意义)', async () => {
    vi.mocked(listRunSchemes).mockResolvedValue([schemeOf('s1')])
    const { schemesOf } = useSuiteSchemes()
    expect(await schemesOf('sc-t4')).toHaveLength(1)

    vi.mocked(listRunSchemes).mockRejectedValue(new Error('boom'))
    expect(await schemesOf('sc-t4')).toHaveLength(1)            // 旧值兜住
    await schemesOf('sc-t4', true)
    expect(vi.mocked(listRunSchemes)).toHaveBeenCalledTimes(2)   // force 重试过一次,仍失败
    expect(await schemesOf('sc-t4')).toHaveLength(1)            // 依旧兜住
  })

  it('defaultSchemeOf:读不到 → null,不冒充「没有默认方案」', async () => {
    vi.mocked(listRunSchemes).mockRejectedValueOnce(new Error('boom'))
    const { defaultSchemeOf } = useSuiteSchemes()
    expect(await defaultSchemeOf('sc-t5')).toBeNull()
  })

  it('datasetOf 维持原语义:失败 → null(数据行是增强信息,跳过该行)', async () => {
    vi.mocked(getDataSet).mockRejectedValue(new Error('boom'))
    const { datasetOf } = useSuiteSchemes()
    expect(await datasetOf('ds-t6')).toBeNull()
  })
})
