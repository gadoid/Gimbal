/**
 * Runner · 第三十一轮评审整改(2026-12-25):回到标签页的重检、行级冲突的
 * 定位链接、「执行配置或账户组合在预检后有变化」的说法。
 *
 * - 重检只在从修复入口另开过标签页之后做:此前窗口一拿到焦点就整队重检
 *   (点一下开发工具、从地址栏回来都算),且把发起被拒时的行级冲突定位链接
 *   一并清掉 —— 重检不扫数据行,切回窗口也不是对冲突的修复;
 * - 定位链接只在生效上下文换了(换方案 / 改绑定 / 改凭证来源)时作废;
 * - 409 run_resources_changed 是后端在产生任何副作用之前的拒绝,不是配置
 *   问题:按最新内容重跑预检、条留在队列,不说成「预检未过」、不计进失败。
 *
 * 装配与 Runner.panel-sync 同一套(真右栏面板,只桩生效预览弹窗)。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { enableAutoUnmount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import type { Ref } from 'vue'
import { precheckRun, runScenario } from '@/api/scenario-composer'
import type { SchemeV2 } from '@/api/scenario-composer'
import { ApiError } from '@/api/httpError'
import { useAuthStore } from '@/stores/auth'
import { toast } from '@/utils/toast'
import { mountAndQueue, settled, pc } from '@/test-utils/runner'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

const SCHEMES = vi.hoisted((): SchemeV2[] => [
  {
    schemeId: 'default', name: '默认', isDefault: true,
    dataSetSelection: [], injectionEntryIds: [], serviceBindings: {}, options: {},
  },
  {
    schemeId: 's-custom', name: '自建', isDefault: false,
    dataSetSelection: [{ datasetId: 'ds-9' }], injectionEntryIds: [], serviceBindings: {}, options: {},
  },
])

vi.mock('@/api/scenario-composer', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/scenario-composer')>()
  return {
    ...orig,
    listScenarioOptions: vi.fn().mockResolvedValue({
      items: [{ scenarioId: 'sc-1', name: '场景一', visibility: 'private' }],
      total: 1,
    }),
    listRunSchemes: vi.fn().mockResolvedValue(SCHEMES),
    precheckRun: vi.fn(),
    runScenario: vi.fn().mockResolvedValue({ runId: 'r', executionId: 1 }),
  }
})

vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: vi.fn().mockResolvedValue([]),
}))

vi.mock('@/api/service-aliases', () => ({
  listAllAliases: vi.fn().mockResolvedValue([]),
}))

vi.mock('@/api/environments', () => ({
  listEnvironments: vi.fn().mockResolvedValue([{ id: 1, name: 'SIT' }]),
}))

vi.mock('@/composables/useRunAssembly', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/composables/useRunAssembly')>()
  const { ref } = await import('vue')
  return {
    ...orig,
    useRunAssembly: (sid: Ref<string | null>) => {
      const scenario = ref<Record<string, unknown> | null>(null)
      const schemes = ref<SchemeV2[]>([])
      const loading = ref(false)
      const loadError = ref('')
      const load = vi.fn(async () => {
        loading.value = true
        await Promise.resolve()
        scenario.value = { meta: { scenarioId: sid.value, name: '场景' }, projectId: 7, stepCount: 2 }
        schemes.value = SCHEMES
        loading.value = false
      })
      const invalidate = vi.fn(() => {
        loading.value = false
        loadError.value = ''
      })
      return {
        load, invalidate, loading, loadError, scenario, schemes,
        draft: ref({ definition: { config: { participants: [] } } }),
        dataSets: ref([]), registry: ref({ entries: [] }),
        serviceRows: ref([{ service: 'svc-a', declaredUrl: null }]),
        stepNames: ref(['登录', '下单']), surface: { deadIds: ref([]) },
      }
    },
  }
})

enableAutoUnmount(afterEach)

type W = ReturnType<typeof mountAndQueue> extends Promise<infer U> ? U : never

const conflictRejection = () => new ApiError(
  409, 'participant_override_conflict',
  '本次的临时调整与数据行的账号列指向不同的身份',
  {
    participants: [{ label: 'p1-svc', identity: 'tmp-entry' }],
    rows: [{ datasetId: 'ds-1', rowIndex: 0, slot: 'p1-svc', alias: 'x' }],
  },
)
const locateLink = (w: W) => w.findAll('a').find((a) => a.text().includes('定位到 ds-1 行 0'))
const prechecks = () => vi.mocked(precheckRun).mock.calls.length
const summary = () => [
  ...vi.mocked(toast.warning).mock.calls,
  ...vi.mocked(toast.success).mock.calls,
].map((c) => JSON.stringify(c)).join(' | ')

/** 点一条另开标签页的去处链接:只拦掉 jsdom 的默认跳转,组件自己的 click 照走 */
async function clickBlankLink(w: W, sel: string): Promise<void> {
  const once = (e: Event) => { e.preventDefault(); window.removeEventListener('click', once, true) }
  window.addEventListener('click', once, true)
  await w.get(sel).trigger('click')
}

async function launchRejectedOnce(w: W, e: ApiError): Promise<void> {
  vi.mocked(runScenario).mockRejectedValueOnce(e)
  await w.get('[data-testid="runner-launch"]').trigger('click')
  await settled()
}

describe('Runner · 切回本页的重检(第三十一轮评审整改)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    useAuthStore().projects = [
      { id: 7, name: '示例项目', kind: 'normal', role: 'member' },
    ] as never
    vi.mocked(precheckRun).mockReset().mockImplementation(async ([it]) => [pc(it?.schemeId ?? 'default')])
    vi.mocked(runScenario).mockReset().mockResolvedValue({ runId: 'r', executionId: 1 })
    vi.mocked(toast.warning).mockClear()
    vi.mocked(toast.success).mockClear()
  })

  it('只是切回窗口(没点过修复入口):不重检', async () => {
    const w = await mountAndQueue('sc-1')
    const count = prechecks()
    window.dispatchEvent(new Event('focus'))
    await settled()
    expect(prechecks()).toBe(count)
    w.unmount()
  })

  it('从修复入口另开过标签页、再切回来:整队重检一次;再切回来不重复', async () => {
    // 数据集被删(后端对方案自身的问题置 schemeValid=false)→ 未过的那一行带
    // 「去方案工作台修复 ↗」(另开标签页的去处)
    const w = await mountAndQueue('sc-1', () => pc({ schemeValid: false, deadDatasetIds: ['ds-9'] }))
    const count = prechecks()
    const sel = '[data-testid="precheck-0"] a.pc-fix[target="_blank"][href*="/schemes"]'
    expect(w.get(sel).attributes('href')).toContain('/scenarios/sc-1/schemes')
    await clickBlankLink(w, sel)
    window.dispatchEvent(new Event('focus'))
    await settled()
    expect(prechecks()).toBe(count + 1)
    // 标记取一次清一次:没再点去处,再切回不重检
    window.dispatchEvent(new Event('focus'))
    await settled()
    expect(prechecks()).toBe(count + 1)
    w.unmount()
  })

  it('切回重检不清行级冲突的定位链接(重检不扫数据行,切回也不是修复)', async () => {
    const w = await mountAndQueue('sc-1')
    await launchRejectedOnce(w, conflictRejection())
    expect(locateLink(w), '发起被拒后出定位链接').toBeDefined()
    expect(locateLink(w)!.attributes('href')).toContain('dataset=ds-1')
    const count = prechecks()
    // 从定位链接去工作台看那一行、再切回来
    await clickBlankLink(w, 'a.pc-fix[target="_blank"][href*="dataset=ds-1"]')
    window.dispatchEvent(new Event('focus'))
    await settled()
    expect(prechecks()).toBe(count + 1)
    expect(locateLink(w), '重检之后定位链接还在').toBeDefined()
    w.unmount()
  })

  it('换了方案(生效上下文变了)才清掉定位链接:它说的是上一个方案的数据行', async () => {
    const w = await mountAndQueue('sc-1')
    await launchRejectedOnce(w, conflictRejection())
    expect(locateLink(w)).toBeDefined()
    await w.get('[data-testid="queue-scheme"]').setValue('s-custom')
    await settled()
    expect(locateLink(w)).toBeUndefined()
    w.unmount()
  })

  it('点「重新预检」(同一上下文的强制重检)也不清定位链接', async () => {
    // 入队那一次预检通过(能发起);之后预检回「未过」(凭证条目未装载)
    let calls = 0
    const w = await mountAndQueue('sc-1', () =>
      (calls++ === 0 ? pc({}) : pc({ missingAuths: ['svc-a'] })))
    await launchRejectedOnce(w, conflictRejection())
    expect(locateLink(w)).toBeDefined()
    // 从定位链接去工作台、切回来:重检回「未过」,卡片上出「重新预检」键
    await clickBlankLink(w, 'a.pc-fix[target="_blank"][href*="dataset=ds-1"]')
    window.dispatchEvent(new Event('focus'))
    await settled()
    const retry = w.get('[data-testid="precheck-retry-0"]')   // 未过的行带「重新预检」
    const count = prechecks()
    await retry.trigger('click')
    await settled()
    expect(prechecks()).toBe(count + 1)
    expect(locateLink(w), '同一上下文重检之后定位链接还在').toBeDefined()
    w.unmount()
  })

  it('409 run_resources_changed:不说成「预检未过」、不计失败,按最新内容重检后留在队列', async () => {
    const w = await mountAndQueue('sc-1', () => pc({ resourceVersion: '4.1/-' }))
    const count = prechecks()
    await launchRejectedOnce(w, new ApiError(
      409, 'run_resources_changed', '执行配置或账户组合在预检后已变化，请重新检查并确认后再运行'))
    expect(prechecks(), '被拒后按最新内容重跑预检').toBe(count + 1)
    const text = summary()
    expect(text).not.toContain('预检未过')
    expect(text).not.toContain('条失败')
    expect(text).toContain('执行配置或账户组合在预检后有变化')
    expect(text).toContain('0/1 条已发起')
    // 条还在队列里,等看过结论再启动
    expect(w.find('[data-testid="runner-launch"]').exists()).toBe(true)
    w.unmount()
  })
})
