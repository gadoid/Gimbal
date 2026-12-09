/**
 * IntegrationEditDialog — 集成任务编辑(模板的建议值:名称 / 执行方案 /
 * 触发周期 / 结果策略)。只提交改动的字段;方案清单加载失败显性成错误行 +
 * 重试,当前方案不被悄悄换成「默认方案」;切任务后前一次的晚到响应作废。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import IntegrationEditDialog from '@/components/integration/IntegrationEditDialog.vue'
import type { IntegrationTaskItem } from '@/api/integration'

vi.mock('@/api/integration', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/integration')>()),
  patchIntegrationTask: vi.fn(),
  integrationErr: vi.fn((e: unknown) => (e as Error).message),
}))
vi.mock('@/api/scenario-composer', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/scenario-composer')>()),
  listRunSchemes: vi.fn(),
}))
vi.mock('@/utils/toast', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))

import { patchIntegrationTask } from '@/api/integration'
import { listRunSchemes } from '@/api/scenario-composer'
import type { SchemeV2 } from '@/api/scenario-composer'
import { toast } from '@/utils/toast'

function schemeOf(id: string, name: string, isDefault = false): SchemeV2 {
  return {
    schemeId: id, name, isDefault,
    dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
    options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
    repairStatus: 'ready', revision: 1,
  } as unknown as SchemeV2
}

function taskOf(over: Partial<IntegrationTaskItem> = {}): IntegrationTaskItem {
  return {
    id: 42,
    name: '每日冒烟',
    ownerId: 1,
    mine: true,
    visibility: 'private',
    projectId: 7,
    targetType: 'scenario',
    scenarioId: 'sc-1',
    suiteId: null,
    schemeId: null,
    targetSystem: '',
    triggerCron: '*/5 * * * *',
    cronText: '每 5 分钟',
    resultPolicy: 'latest',
    cardTemplate: 'status',
    removed: false,
    instance: null,
    ...over,
  }
}

const SCHEMES = [schemeOf('sm-1', '方案一', true), schemeOf('sm-2', '方案二')]

async function mountDialog(task = taskOf()) {
  vi.mocked(listRunSchemes).mockResolvedValue(SCHEMES)
  const w = mount(IntegrationEditDialog, {
    props: { open: true, task },
    attachTo: document.body,
  })
  await flushPromises()
  return w
}

describe('IntegrationEditDialog — 模板建议值编辑', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    document.body.innerHTML = ''
  })

  it('按任务现值预填;没有改动时「保存」不可点', async () => {
    const w = await mountDialog(taskOf({ schemeId: 'sm-2', triggerCron: '0 * * * *', resultPolicy: 'on_change' }))
    expect((w.find('[data-testid="ig-edit-name"]').element as HTMLInputElement).value).toBe('每日冒烟')
    expect((w.find('[data-testid="ig-edit-scheme"]').element as HTMLSelectElement).value).toBe('sm-2')
    expect((w.find('[data-testid="ig-edit-cron"]').element as HTMLInputElement).value).toBe('0 * * * *')
    expect((w.find('[data-testid="ig-edit-policy"]').element as HTMLSelectElement).value).toBe('on_change')
    expect(w.findAll('[data-testid="ig-edit-scheme"] option').map((o) => o.text()))
      .toEqual(['默认方案', '方案一(默认)', '方案二'])
    expect((w.find('[data-testid="ig-edit-save"]').element as HTMLButtonElement).disabled).toBe(true)
    w.unmount()
  })

  it('只提交改动的字段:改名称只发 name;四项都改则四项都发', async () => {
    vi.mocked(patchIntegrationTask).mockResolvedValue(taskOf({ name: '每小时冒烟' }))
    let w = await mountDialog(taskOf({ schemeId: 'sm-1' }))
    await w.find('[data-testid="ig-edit-name"]').setValue(' 每小时冒烟 ')
    await w.find('[data-testid="ig-edit-save"]').trigger('click')
    await flushPromises()
    expect(patchIntegrationTask).toHaveBeenCalledWith(42, { name: '每小时冒烟' })
    expect(w.emitted('saved')?.[0]?.[0]).toMatchObject({ name: '每小时冒烟' })
    expect(w.emitted('close')).toHaveLength(1)
    w.unmount()

    vi.mocked(patchIntegrationTask).mockClear()
    w = await mountDialog(taskOf({ schemeId: 'sm-1' }))
    await w.find('[data-testid="ig-edit-name"]').setValue('夜间巡检')
    await w.find('[data-testid="ig-edit-scheme"]').setValue('sm-2')
    await w.find('[data-testid="ig-edit-cron"]').setValue('0 3 * * *')
    await w.find('[data-testid="ig-edit-policy"]').setValue('on_change')
    await w.find('[data-testid="ig-edit-save"]').trigger('click')
    await flushPromises()
    expect(patchIntegrationTask).toHaveBeenCalledWith(42, {
      name: '夜间巡检', schemeId: 'sm-2', triggerCron: '0 3 * * *', resultPolicy: 'on_change',
    })
    w.unmount()
  })

  it('显式方案清回默认 = 提交空串(不是不改);名称清空不可保存', async () => {
    vi.mocked(patchIntegrationTask).mockResolvedValue(taskOf())
    const w = await mountDialog(taskOf({ schemeId: 'sm-2' }))
    await w.find('[data-testid="ig-edit-scheme"]').setValue('')
    expect((w.find('[data-testid="ig-edit-save"]').element as HTMLButtonElement).disabled).toBe(false)
    await w.find('[data-testid="ig-edit-save"]').trigger('click')
    await flushPromises()
    expect(patchIntegrationTask).toHaveBeenCalledWith(42, { schemeId: '' })
    w.unmount()

    const w2 = await mountDialog()
    await w2.find('[data-testid="ig-edit-name"]').setValue('   ')
    expect((w2.find('[data-testid="ig-edit-save"]').element as HTMLButtonElement).disabled).toBe(true)
    w2.unmount()
  })

  it('后端拒绝(如 cron 无效)在弹窗里原样呈现,不关闭', async () => {
    vi.mocked(patchIntegrationTask).mockRejectedValue(new Error('cron 表达式无效'))
    const w = await mountDialog()
    await w.find('[data-testid="ig-edit-cron"]').setValue('not-a-cron')
    await w.find('[data-testid="ig-edit-save"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="ig-edit-err"]').text()).toContain('cron 表达式无效')
    expect(w.emitted('close')).toBeUndefined()
    expect(w.find('[data-testid="ig-edit-dialog"]').exists()).toBe(true)
    w.unmount()
  })

  it('方案清单加载失败:错误行 + 重试;当前方案保留并标明清单没取到,不被换成「默认方案」', async () => {
    vi.mocked(listRunSchemes).mockRejectedValueOnce(new Error('方案拉取失败'))
    const w = await mountDialog(taskOf({ schemeId: 'sm-9' }))
    const err = w.find('[data-testid="ig-edit-scheme-err"]')
    expect(err.exists()).toBe(true)
    expect(err.text()).toContain('方案拉取失败')
    const sel = w.find('[data-testid="ig-edit-scheme"]').element as HTMLSelectElement
    expect(sel.value).toBe('sm-9')
    expect(w.findAll('[data-testid="ig-edit-scheme"] option').map((o) => o.text()))
      .toEqual(['默认方案', '当前方案(清单加载失败)'])

    // 不改方案直接保存别的字段:失败的那次读取不能让方案被悄悄改掉
    vi.mocked(patchIntegrationTask).mockResolvedValue(taskOf({ name: '改名' }))
    await w.find('[data-testid="ig-edit-name"]').setValue('改名')
    await w.find('[data-testid="ig-edit-save"]').trigger('click')
    await flushPromises()
    expect(patchIntegrationTask).toHaveBeenCalledWith(42, { name: '改名' })
    w.unmount()
  })

  it('重试成功补齐选项;当前指定的方案已不在清单里时单独标出(建议方案失效)', async () => {
    vi.mocked(listRunSchemes).mockRejectedValueOnce(new Error('boom'))
    const w = await mountDialog(taskOf({ schemeId: 'sm-9' }))
    await w.find('[data-testid="ig-edit-scheme-retry"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="ig-edit-scheme-err"]').exists()).toBe(false)
    expect(w.findAll('[data-testid="ig-edit-scheme"] option').map((o) => o.text()))
      .toEqual(['默认方案', '已不在方案清单里(sm-9)', '方案一(默认)', '方案二'])
    w.unmount()
  })

  it('切任务后,前一个任务的晚到方案清单作废,不串进当前下拉', async () => {
    let resolveA!: (v: SchemeV2[]) => void
    vi.mocked(listRunSchemes)
      .mockReturnValueOnce(new Promise<SchemeV2[]>((res) => { resolveA = res }))
      .mockResolvedValueOnce([schemeOf('sm-b', 'B的方案', true)])
    const w = await mountDialog(taskOf({ id: 1, name: '任务A', scenarioId: 'sc-a' }))
    expect(w.findAll('[data-testid="ig-edit-scheme"] option')).toHaveLength(1)   // 加载中

    await w.setProps({ task: taskOf({ id: 2, name: '任务B', scenarioId: 'sc-b' }) })
    await flushPromises()
    expect((w.find('[data-testid="ig-edit-name"]').element as HTMLInputElement).value).toBe('任务B')

    resolveA([schemeOf('sm-a', 'A的方案')])       // A 的晚到响应这时才回来
    await flushPromises()
    expect(w.findAll('[data-testid="ig-edit-scheme"] option').map((o) => o.text()))
      .toEqual(['默认方案', 'B的方案(默认)'])

    // 改在 B 上:提交的是 B 的 id
    vi.mocked(patchIntegrationTask).mockResolvedValue(taskOf({ id: 2 }))
    await w.find('[data-testid="ig-edit-name"]').setValue('任务B 改名')
    await w.find('[data-testid="ig-edit-save"]').trigger('click')
    await flushPromises()
    expect(patchIntegrationTask).toHaveBeenCalledWith(2, { name: '任务B 改名' })
    w.unmount()
  })

  it('成功后提示已保存;没有场景的任务方案下拉不可用', async () => {
    vi.mocked(patchIntegrationTask).mockResolvedValue(taskOf({ name: '新名' }))
    const w = await mountDialog(taskOf({ scenarioId: null }))
    expect((w.find('[data-testid="ig-edit-scheme"]').element as HTMLSelectElement).disabled).toBe(true)
    expect(listRunSchemes).not.toHaveBeenCalled()
    await w.find('[data-testid="ig-edit-name"]').setValue('新名')
    await w.find('[data-testid="ig-edit-save"]').trigger('click')
    await flushPromises()
    expect(toast.success).toHaveBeenCalledWith('已保存')
    w.unmount()
  })
})
