/**
 * RerunPreviewDialog —— 重跑前说明(页面稿 P15;第五步 5-5)。
 *
 * 钉住:①打开即读预览,读时 / 读败的形态;②普通重跑两栏(会沿用 / 会重新解析)
 * 与「不带过去」只列记了的;旧行缺键写「未记录」置灰;③集成重跑:不沿用、按
 * 订阅当前确认值,按钮文案「按订阅重跑」;④Suite / 临时调用:只给指路,没有确认
 * 键,链接键跳去运行 Suite;⑤确认 → rerunExecution → done;失败 → failed;关闭
 * → close。文案全来自后端,弹窗不自推规则。
 */
import { afterEach, describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount, enableAutoUnmount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import RerunPreviewDialog from '@/components/executions/RerunPreviewDialog.vue'
import { getRerunPreview, rerunExecution, type RerunPreview } from '@/api/executions'

vi.mock('@/api/executions', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/executions')>()
  return {
    ...orig,
    getRerunPreview: vi.fn(),
    rerunExecution: vi.fn().mockResolvedValue({ runId: 'r-1', executionId: 99 }),
  }
})

enableAutoUnmount(afterEach)

const REPLAY: RerunPreview = {
  mode: 'replay', note: null, suiteId: null, link: null,
  replayed: [
    { key: 'dataSets', label: '数据集', value: 'ds-a、ds-b', recorded: true },
    { key: 'scheme', label: '执行方案', value: '回归方案 · sch-7', recorded: true },
  ],
  resolved: [
    { key: 'scenarioContent', label: '场景内容', value: '当前版本', recorded: true },
    { key: 'execConfig', label: '执行配置', value: '这条执行未记录配置终值', recorded: false },
  ],
  dropped: [
    { key: 'batchId', label: '批次键', value: 'b-old', recorded: true },
    { key: 'clientRef', label: '调用方对账键', value: '无', recorded: false },
  ],
}
const INTEGRATION: RerunPreview = {
  mode: 'integration', note: '集成任务的重跑等同手动触发', suiteId: null, link: null,
  replayed: [], resolved: [
    { key: 'subscriptionConsent', label: '订阅确认值', value: '按当前确认值', recorded: true }],
  dropped: [],
}
const SUITE: RerunPreview = {
  mode: 'unsupported', note: 'Suite 编排执行不能按配方重放,请重新运行该 Suite',
  suiteId: 9, link: '/suites/9', replayed: [], resolved: [], dropped: [],
}

function q(testid: string): HTMLElement | null {
  return document.querySelector(`[data-testid="${testid}"]`)
}

async function mountDialog(open = true) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/suites/:id', component: { template: '<div/>' } }],
  })
  router.push('/')
  await router.isReady()
  const w = mount(RerunPreviewDialog, {
    props: { open, executionId: 12, title: '执行 #12' },
    attachTo: document.body,
    global: { plugins: [router] },
  })
  await flushPromises()
  return { w, router }
}

beforeEach(() => {
  vi.mocked(rerunExecution).mockReset().mockResolvedValue({ runId: 'r-1', executionId: 99 })
  vi.mocked(getRerunPreview).mockReset()
  document.body.innerHTML = ''
})

describe('RerunPreviewDialog — 读取', () => {
  it('打开即按执行号读预览;读时只有「读取中」', async () => {
    let resolve!: (v: RerunPreview) => void
    vi.mocked(getRerunPreview).mockReturnValue(new Promise<RerunPreview>((r) => { resolve = r }))
    const { w } = await mountDialog()
    expect(getRerunPreview).toHaveBeenCalledWith(12)
    expect(q('rerun-preview-loading')?.textContent).toContain('读取中')
    expect(q('rerun-preview-confirm')).toBeNull()
    resolve(REPLAY)
    await flushPromises()
    expect(q('rerun-preview-replayed-scheme')?.textContent?.trim()).toBe('回归方案 · sch-7')
    w.unmount()
  })

  it('没打开不读;读失败给错误、不出确认键', async () => {
    vi.mocked(getRerunPreview).mockRejectedValue(new Error('boom'))
    const { w } = await mountDialog(false)
    expect(getRerunPreview).not.toHaveBeenCalled()
    await w.setProps({ open: true })
    await flushPromises()
    expect(q('rerun-preview-error')?.textContent).toContain('boom')
    expect(q('rerun-preview-confirm')).toBeNull()
  })
})

describe('RerunPreviewDialog — 普通重跑', () => {
  it('两栏:会沿用 / 会重新解析;不带过去只列记了的', async () => {
    vi.mocked(getRerunPreview).mockResolvedValue(REPLAY)
    const { w } = await mountDialog()
    expect(q('rerun-preview-replayed')?.textContent).toContain('会沿用')
    expect(q('rerun-preview-replayed-dataSets')?.textContent?.trim()).toBe('ds-a、ds-b')
    expect(q('rerun-preview-resolved-scenarioContent')?.textContent?.trim()).toBe('当前版本')
    const dropped = q('rerun-preview-dropped')?.textContent ?? ''
    expect(dropped).toContain('批次键 b-old')
    expect(dropped).not.toContain('调用方对账键')
    expect(q('rerun-preview-confirm')?.textContent?.trim()).toBe('确认重跑')
    w.unmount()
  })

  it('旧行缺键:写「未记录」并置灰(recorded 假)', async () => {
    vi.mocked(getRerunPreview).mockResolvedValue(REPLAY)
    const { w } = await mountDialog()
    const line = q('rerun-preview-resolved-execConfig')
    expect(line?.textContent?.trim()).toBe('未记录')
    expect(line?.classList.contains('rp-unrecorded')).toBe(true)
    w.unmount()
  })

  it('确认 → rerunExecution(执行号)→ done;不在确认前发起', async () => {
    vi.mocked(getRerunPreview).mockResolvedValue(REPLAY)
    const { w } = await mountDialog()
    expect(rerunExecution).not.toHaveBeenCalled()
    q('rerun-preview-confirm')!.click()
    await flushPromises()
    expect(rerunExecution).toHaveBeenCalledWith(12)
    expect(w.emitted('done')?.[0]).toEqual([{ runId: 'r-1', executionId: 99 }])
    w.unmount()
  })

  it('连点只发一次:发起在途时再点不重复提交,键禁用;回来后恢复', async () => {
    vi.mocked(getRerunPreview).mockResolvedValue(REPLAY)
    let release: (v: { runId: string; executionId: number }) => void = () => {}
    vi.mocked(rerunExecution).mockImplementationOnce(
      () => new Promise((resolve) => { release = resolve }))
    const { w } = await mountDialog()
    const btn = q('rerun-preview-confirm') as HTMLButtonElement
    btn.click()
    await flushPromises()
    btn.click()          // 在途:再点两次
    btn.click()
    expect(rerunExecution).toHaveBeenCalledTimes(1)
    expect(btn.disabled).toBe(true)
    expect(btn.textContent?.trim()).toBe('重跑中…')
    release({ runId: 'r-1', executionId: 99 })
    await flushPromises()
    expect(w.emitted('done')).toHaveLength(1)
    expect(btn.disabled).toBe(false)
    w.unmount()
  })

  it('发起失败 → failed(原样交给宿主解释错误码)', async () => {
    vi.mocked(getRerunPreview).mockResolvedValue(REPLAY)
    vi.mocked(rerunExecution).mockRejectedValue(new Error('409'))
    const { w } = await mountDialog()
    q('rerun-preview-confirm')!.click()
    await flushPromises()
    expect(w.emitted('done')).toBeUndefined()
    expect((w.emitted('failed')?.[0]?.[0] as Error).message).toBe('409')
    w.unmount()
  })
})

describe('RerunPreviewDialog — 集成 / 不支持', () => {
  it('集成重跑:说明先行,会沿用写「不沿用」,按钮是「按订阅重跑」', async () => {
    vi.mocked(getRerunPreview).mockResolvedValue(INTEGRATION)
    const { w } = await mountDialog()
    expect(q('rerun-preview-note')?.textContent).toContain('等同手动触发')
    expect(q('rerun-preview-replayed')?.textContent).toContain('不沿用原执行冻结的配置')
    expect(q('rerun-preview-resolved-subscriptionConsent')?.textContent?.trim()).toBe('按当前确认值')
    expect(q('rerun-preview-confirm')?.textContent?.trim()).toBe('按订阅重跑')
    w.unmount()
  })

  it('Suite:只给指路,没有确认键;链接键关掉并跳去运行 Suite', async () => {
    vi.mocked(getRerunPreview).mockResolvedValue(SUITE)
    const { w, router } = await mountDialog()
    expect(q('rerun-preview-note')?.textContent).toContain('重新运行该 Suite')
    expect(q('rerun-preview-confirm')).toBeNull()
    expect(q('rerun-preview-replayed')).toBeNull()
    q('rerun-preview-link')!.click()
    await flushPromises()
    expect(w.emitted('close')).toHaveLength(1)
    expect(router.currentRoute.value.fullPath).toBe('/suites/9')
    w.unmount()
  })

  it('临时调用:没有链接就没有任何动作键,只剩取消;取消 → close', async () => {
    vi.mocked(getRerunPreview).mockResolvedValue({ ...SUITE, suiteId: null, link: null })
    const { w } = await mountDialog()
    expect(q('rerun-preview-confirm')).toBeNull()
    expect(q('rerun-preview-link')).toBeNull()
    q('rerun-preview-cancel')!.click()
    await flushPromises()
    expect(w.emitted('close')).toHaveLength(1)
    w.unmount()
  })
})
