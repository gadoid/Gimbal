/**
 * IntegrationCreateDialog — 方案下拉的三态与晚到隔离(台账 §3.88 同款①)。
 * 修前 listRunSchemes 失败落空数组:下拉只剩「默认方案」,让人以为场景
 * 只有默认方案。现在失败显性成错误行 + 就地重试;切场景后前一次的晚到
 * 响应作废(与 useSchemeLists 同一纪律)。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import IntegrationCreateDialog from '@/components/integration/IntegrationCreateDialog.vue'
import type { ScenarioPreview } from '@/api/integration'

vi.mock('@/api/integration', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/integration')>()),
  fetchScenarioPreview: vi.fn(),
  integrationErr: vi.fn((e: unknown) => (e as Error).message),
}))
vi.mock('@/api/scenario-composer', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/scenario-composer')>()),
  listProjectScenarios: vi.fn(),
  listRunSchemes: vi.fn(),
}))
vi.mock('@/api/projects', () => ({
  getPublicProjectId: vi.fn(),
  listMemberProjects: vi.fn(),
}))
vi.mock('@/utils/toast', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))

import { fetchScenarioPreview } from '@/api/integration'
import { listProjectScenarios, listRunSchemes } from '@/api/scenario-composer'
import type { SchemeV2 } from '@/api/scenario-composer'

function schemeOf(id: string, name: string, isDefault = false): SchemeV2 {
  return {
    schemeId: id, name, isDefault,
    dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
    options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
    repairStatus: 'ready', revision: 1,
  } as unknown as SchemeV2
}

const PREVIEW: ScenarioPreview = {
  workingPreview: false, authAliases: [], missingCredentials: [],
} as unknown as ScenarioPreview

function deferred<T>(): { promise: Promise<T>; resolve: (v: T) => void; reject: (e: unknown) => void } {
  let resolve!: (v: T) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
  return { promise, resolve, reject }
}

async function mountDialog() {
  vi.mocked(listProjectScenarios).mockResolvedValue({
    items: [
      { meta: { scenarioId: 'sc-a', name: '场景A' } },
      { meta: { scenarioId: 'sc-b', name: '场景B' } },
    ],
  } as never)
  vi.mocked(fetchScenarioPreview).mockResolvedValue(PREVIEW)
  const w = mount(IntegrationCreateDialog, {
    props: { open: true, projectId: 5, projectKind: 'normal', projectName: '样例项目' },
    attachTo: document.body,
  })
  await flushPromises()
  return w
}

describe('IntegrationCreateDialog — 方案下拉三态与晚到隔离', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    document.body.innerHTML = ''
  })

  it('方案加载失败显性成错误行并可就地重试;重试成功补齐选项', async () => {
    const w = await mountDialog()
    vi.mocked(listRunSchemes).mockRejectedValueOnce(new Error('方案拉取失败'))

    await w.find('[data-testid="ig-form-scenario"]').setValue('sc-a')
    await flushPromises()
    const err = w.find('[data-testid="ig-form-scheme-err"]')
    expect(err.exists()).toBe(true)
    expect(err.text()).toContain('方案拉取失败')
    expect(err.find('[data-testid="ig-form-scheme-retry"]').exists()).toBe(true)
    // 失败不当「没有方案」:错误行在,选项区不再冒充「只有默认方案」
    expect(w.findAll('[data-testid="ig-form-scheme"] option')).toHaveLength(1)

    vi.mocked(listRunSchemes).mockResolvedValueOnce([
      schemeOf('sm-1', '方案一', true),
    ])
    await w.find('[data-testid="ig-form-scheme-retry"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="ig-form-scheme-err"]').exists()).toBe(false)
    expect(w.findAll('[data-testid="ig-form-scheme"] option').map((o) => o.text()))
      .toEqual(['默认方案', '方案一(默认)'])
    // 预检照常进行(方案失败不挡预检)
    expect(fetchScenarioPreview).toHaveBeenCalled()
    w.unmount()
  })

  it('真没有方案与加载失败分开:空清单不出现错误行', async () => {
    const w = await mountDialog()
    vi.mocked(listRunSchemes).mockResolvedValueOnce([] as never)

    await w.find('[data-testid="ig-form-scenario"]').setValue('sc-a')
    await flushPromises()
    expect(w.find('[data-testid="ig-form-scheme-err"]').exists()).toBe(false)
    expect(w.findAll('[data-testid="ig-form-scheme"] option')).toHaveLength(1)
    w.unmount()
  })

  it('切场景后,前一个场景的晚到响应作废,不串进当前下拉', async () => {
    const w = await mountDialog()
    const a = deferred<SchemeV2[]>()
    const b = deferred<SchemeV2[]>()
    vi.mocked(listRunSchemes)
      .mockReturnValueOnce(a.promise)
      .mockReturnValueOnce(b.promise)

    await w.find('[data-testid="ig-form-scenario"]').setValue('sc-a')
    await w.find('[data-testid="ig-form-scenario"]').setValue('sc-b')
    // A 的晚到响应这时才回来:应作废,不写进 B 的下拉
    a.resolve([schemeOf('sm-a', 'A的方案')])
    await flushPromises()
    expect(w.findAll('[data-testid="ig-form-scheme"] option')).toHaveLength(1)   // 仍在加载
    expect(w.find('[data-testid="ig-form-scheme-err"]').exists()).toBe(false)

    b.resolve([schemeOf('sm-b', 'B的方案', true)])
    await flushPromises()
    expect(w.findAll('[data-testid="ig-form-scheme"] option').map((o) => o.text()))
      .toEqual(['默认方案', 'B的方案(默认)'])
    w.unmount()
  })

  it('重试也守晚到隔离:重试在途时切场景,重试的响应作废', async () => {
    const w = await mountDialog()
    vi.mocked(listRunSchemes).mockRejectedValueOnce(new Error('第一次失败'))
    await w.find('[data-testid="ig-form-scenario"]').setValue('sc-a')
    await flushPromises()

    const retry = deferred<SchemeV2[]>()
    vi.mocked(listRunSchemes).mockReturnValueOnce(retry.promise)
    await w.find('[data-testid="ig-form-scheme-retry"]').trigger('click')
    await w.find('[data-testid="ig-form-scenario"]').setValue('sc-b')     // 重试在途时切走
    retry.resolve([schemeOf('sm-a', 'A的方案')])
    await flushPromises()
    expect(w.findAll('[data-testid="ig-form-scheme"] option')).toHaveLength(1)
    expect(w.findAll('[data-testid="ig-form-scheme"] option').map((o) => o.text()))
      .not.toContain('A的方案')
    w.unmount()
  })
})
