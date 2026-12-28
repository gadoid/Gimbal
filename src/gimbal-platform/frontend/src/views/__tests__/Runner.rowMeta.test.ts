/**
 * Runner 队列条上的一行事实(页面稿 P12;第五步 5-4):每条显示生效配置、
 * 实际凭证池与问题数 —— 数据是这条的批量预检结果里已有的(生效配置由谁定、
 * 哪一行;凭证来源;阻断的原因),纯前端,不加请求。
 *
 * 口径:整批共用的执行配置下拉留在启动条(不下沉到每行),每行回显这一条
 * 实际生效的那一行;问题数 = 阻断这条发起的原因行数(能跑 = 0),没有结论
 * (预检中 / 没应答 / 没完成)不是「问题」,显示「—」;配置不可用时不写成
 * 「不带执行配置」。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { precheckRun } from '@/api/scenario-composer'
import {
  mountAndQueueStubbedPanel, mountRunner, pc, settled,
} from '@/test-utils/runner'
import { queueRowMeta, type RunnerLineCtx } from '@/views/runner/precheckLines'

vi.mock('@/api/scenario-composer', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/scenario-composer')>()
  return {
    ...orig,
    listScenarioOptions: vi.fn().mockResolvedValue({
      items: [{ scenarioId: 'sc-1', name: '场景一', visibility: 'private' }],
      total: 1,
    }),
    listRunSchemes: vi.fn().mockResolvedValue([
      { schemeId: 'default', name: '默认', isDefault: true, dataSetSelection: [],
        injectionEntryIds: [], serviceBindings: {}, options: {} },
    ]),
    precheckRun: vi.fn(),
    runScenario: vi.fn().mockResolvedValue({ runId: 'r', executionId: 1 }),
  }
})

// 执行配置行名单(执行器按它在行名与 id 之间换算):工厂里要用,经 vi.hoisted
// 先于 vi.mock 就位
const ROWS = vi.hoisted(() => [
  { id: 5, name: '商户B视角', isDefault: true, revision: 1, systems: [] },
  { id: 8, name: '审计视角', isDefault: false, revision: 1, systems: [] },
])

vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: vi.fn().mockResolvedValue(ROWS),
  listProjectExecConfigs: vi.fn().mockResolvedValue([]),
}))

vi.mock('@/composables/useRunAssembly', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/composables/useRunAssembly')>()
  const { ref } = await import('vue')
  return {
    ...orig,
    useRunAssembly: () => ({
      load: vi.fn().mockResolvedValue(undefined),
      loading: ref(false), loadError: ref(''),
      scenario: ref(null), schemes: ref([]), dataSets: ref([]),
      registry: ref({ entries: [] }), serviceRows: ref([]),
      stepNames: ref([]), surface: { deadIds: ref([]) },
    }),
  }
})

const ctx: RunnerLineCtx = {
  isSelected: () => true, runProjectId: () => null, execConfigs: () => ROWS,
}

function item(over: Partial<Parameters<typeof queueRowMeta>[0]> = {}) {
  return {
    scenarioId: 'sc-1', schemeId: 'default',
    schemes: [{ schemeId: 'default', isDefault: true }],
    precheck: pc({}), precheckCfgId: '', credentialSource: 'personal' as const,
    payload: null, prechecking: false, ...over,
  }
}

async function rowText(w: Awaited<ReturnType<typeof mountAndQueueStubbedPanel>>, testid: string) {
  return w.get('[data-testid="queue-item-0"]').get(`[data-testid="${testid}"]`).text()
}

describe('Runner 队列条的一行事实 · 纯函数', () => {
  beforeEach(() => { setActivePinia(createPinia()); vi.clearAllMocks() })

  it('生效配置按预检回传的来源与行名:方案固定 / 我的 / 项目 / 跟随项目默认', () => {
    expect(queueRowMeta(item({ precheck: pc({ execConfigId: 8, execConfigSource: 'scheme' }) }), ctx).config)
      .toBe('方案固定 · 审计视角')
    expect(queueRowMeta(item({ precheck: pc({ execConfigId: 8, execConfigSource: 'personal' }) }), ctx).config)
      .toBe('我的配置 · 审计视角')
    expect(queueRowMeta(item({ precheck: pc({ execConfigId: 5, execConfigSource: 'project' }) }), ctx).config)
      .toBe('项目配置 · 商户B视角')
    expect(queueRowMeta(item({ precheck: pc({ execConfigId: 5, execConfigSource: 'project_default' }) }), ctx).config)
      .toBe('跟随项目默认 · 商户B视角')
  })

  it('没有配置行如实写「不带」;行名读不到按 id 点名', () => {
    expect(queueRowMeta(item({ precheck: pc({ execConfigId: null, execConfigSource: null }) }), ctx).config)
      .toBe('不带执行配置')
    expect(queueRowMeta(item({ precheck: pc({ execConfigId: 77, execConfigSource: 'scheme' }) }), ctx).config)
      .toBe('方案固定 · 配置 #77')
  })

  it('配置不可用:不写成「不带」,显示不可用并计 1 项问题', () => {
    const m = queueRowMeta(item({
      precheck: pc({ schemeValid: false, execConfigId: null, execConfigSource: null,
        execConfigError: { code: 'exec_config_not_found', message: 'gone' } }),
    }), ctx)
    expect(m.config).toBe('不可用')
    expect(m.problems).toBe(1)
  })

  it('问题数 = 阻断这条发起的原因行数;能跑 = 0', () => {
    expect(queueRowMeta(item(), ctx).problems).toBe(0)
    const blocked = pc({
      schemeValid: false, missingAuths: ['qa1'],
      loginMissing: [{ alias: 'qa1', system: 'wms', envId: 2 }],
    })
    expect(queueRowMeta(item({ precheck: blocked }), ctx).problems).toBe(2)
    expect(queueRowMeta(item({ precheck: pc({ found: false, schemeValid: false }) }), ctx).problems).toBe(1)
    // 场景不可读:其余字段无意义,配置也写「—」
    expect(queueRowMeta(item({ precheck: pc({ found: false, schemeValid: false }) }), ctx).config).toBe('—')
  })

  it('没有结论不是问题:预检中 / 没应答 / 没完成 → 配置与问题都是「—」', () => {
    expect(queueRowMeta(item({ prechecking: true, precheck: null }), ctx))
      .toEqual({ config: '—', pool: '个人', problems: null })
    expect(queueRowMeta(item({ precheck: null }), ctx).problems).toBeNull()
    const incomplete = queueRowMeta(item({
      precheck: pc({ schemeValid: false, checkError: { code: 'address_lookup_failed' } }),
    }), ctx)
    expect(incomplete.problems).toBeNull()
    expect(incomplete.config).toBe('—')
  })

  it('凭证池跟着这条的凭证来源', () => {
    expect(queueRowMeta(item({ credentialSource: 'project' }), ctx).pool).toBe('项目')
    expect(queueRowMeta(item(), ctx).pool).toBe('个人')
  })
})

describe('Runner 队列条的一行事实 · 界面', () => {
  beforeEach(() => { setActivePinia(createPinia()); vi.clearAllMocks() })

  it('每条队列行都带这一行:生效配置、凭证池、问题数', async () => {
    const w = await mountAndQueueStubbedPanel(pc({ execConfigId: 5, execConfigSource: 'project_default' }))
    expect(await rowText(w, 'queue-meta-config')).toBe('生效配置 跟随项目默认 · 商户B视角')
    expect(await rowText(w, 'queue-meta-pool')).toBe('凭证池 个人')
    expect(await rowText(w, 'queue-meta-problems')).toBe('问题 0 项')
    w.unmount()
  })

  it('整批换了执行配置:行上的生效配置跟着预检结论换成那一行', async () => {
    const w = await mountAndQueueStubbedPanel(pc({ execConfigId: 5, execConfigSource: 'project_default' }))
    vi.mocked(precheckRun).mockResolvedValue([pc({ execConfigId: 8, execConfigSource: 'personal' })])
    await w.get('[data-testid="runner-exec-config"]').setValue('8')
    await settled()
    expect(await rowText(w, 'queue-meta-config')).toBe('生效配置 我的配置 · 审计视角')
    w.unmount()
  })

  it('未过的条:问题数是原因行数,并标红;预检行照旧逐条说原因', async () => {
    const w = await mountAndQueueStubbedPanel(pc({
      schemeValid: false, missingAuths: ['qa1'],
      loginMissing: [{ alias: 'qa1', system: 'wms', envId: 2 }],
    }))
    expect(await rowText(w, 'queue-meta-problems')).toBe('问题 2 项')
    expect(w.get('[data-testid="queue-item-0"]').get('[data-testid="queue-meta-problems"]').classes())
      .toContain('is-bad')
    expect(w.get('[data-testid="precheck-blocked"]').text()).toContain('预检未过')
    w.unmount()
  })

  it('配置不可用:行上写「不可用」,不写成「不带执行配置」', async () => {
    const w = await mountAndQueueStubbedPanel(pc({
      schemeValid: false, execConfigError: { code: 'exec_config_not_found', message: 'gone' },
    }))
    expect(await rowText(w, 'queue-meta-config')).toBe('生效配置 不可用')
    expect(await rowText(w, 'queue-meta-problems')).toBe('问题 1 项')
    w.unmount()
  })

  it('预检中与没应答:没有结论的两样都是「—」', async () => {
    vi.mocked(precheckRun).mockReturnValue(new Promise(() => {}))
    const w = mountRunner({ stubPanel: true })
    await flushPromises()
    await w.get('[data-testid="runner-open-picker"]').trigger('click')
    await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
    await flushPromises()
    expect(await rowText(w, 'queue-meta-config')).toBe('生效配置 —')
    expect(await rowText(w, 'queue-meta-problems')).toBe('问题 —')
    w.unmount()
    vi.mocked(precheckRun).mockRejectedValue(new Error('down'))
    const w2 = mountRunner({ stubPanel: true })
    await flushPromises()
    await w2.get('[data-testid="runner-open-picker"]').trigger('click')
    await w2.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
    await settled()
    expect((await rowText(w2, 'queue-meta-config'))).toBe('生效配置 —')
    expect(await rowText(w2, 'queue-meta-problems')).toBe('问题 —')
    w2.unmount()
  })
})
