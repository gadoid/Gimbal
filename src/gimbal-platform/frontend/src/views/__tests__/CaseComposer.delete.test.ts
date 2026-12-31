/**
 * CaseComposer — 题头「删除」走统一确认,且是红色确认。
 *
 * 确认强度两档(《行操作菜单梳理》修改 7,2026-12-09 拍板):不可恢复的删除
 * 一律 danger。此前这里靠已弃用的 confirmButtonClass 顶红,改传 danger 后由
 * 本用例钉住。建件 / mock 结构抄 CaseComposer.crumb.test.ts。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import CaseComposer from '@/views/CaseComposer.vue'
import * as api from '@/api/scenario-composer'
import { confirmAction } from '@/utils/confirmAction'
import { useScenarioComposerStore } from '@/stores/scenario-composer'
import type { Scenario } from '@/types/scenario-composer'

const mockRoute: { params: { scenarioId: string }; query: Record<string, string> } = {
  params: { scenarioId: 'sc-demo' },
  query: {},
}
vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return {
    ...actual,
    useRoute: () => mockRoute,
    useRouter: () => ({ push: vi.fn(), replace: vi.fn().mockResolvedValue(undefined) }),
  }
})
vi.mock('@/api/constants', () => ({
  list: vi.fn(() => Promise.resolve([])),
  create: vi.fn(),
  patch: vi.fn(),
  remove: vi.fn(),
}))
vi.mock('@/api/auth_sessions', () => ({
  list: vi.fn(() => Promise.resolve([])),
  listAll: vi.fn(() => Promise.resolve(vi.fn(() => Promise.resolve([])))),
}))
vi.mock('@/api/executions', () => ({
  listExecutions: vi.fn(() => Promise.resolve({ items: [], total: 0 })),
}))
vi.mock('@/utils/confirmAction', () => ({ confirmAction: vi.fn(), promptAction: vi.fn() }))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))

function scenario(): Scenario {
  return {
    meta: {
      scenarioId: 'sc-demo',
      name: '订单创建 e2e',
      description: '',
      module: '订单',
      priority: 1,
      author: 'qa',
      owner: 'qa',
      tags: [],
      system: ['fin'],
      version: 'v0.1.0',
      expire: false,
      createTime: '2026-01-01T00:00:00Z',
    },
    steps: [{ call: { service: 'fin-service', method: 'POST', path: '/x' } }] as Scenario['steps'],
    orchestration: { steps: [], resourceMeta: {} },
    dataSetCount: 0,
    stepCount: 1,
    tags: [],
    // 其余位缺省为假(scenarioCaps 补全):只有删除位
    capabilities: { delete: true } as never,
  }
}

describe('CaseComposer — 题头删除是红色确认', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.mocked(confirmAction).mockReset()
  })

  it('点「删除」弹统一确认且带 danger;取消则不删', async () => {
    vi.spyOn(api, 'getScenario').mockResolvedValue(scenario())
    vi.mocked(confirmAction).mockResolvedValue(false)
    const pinia = createPinia()
    setActivePinia(pinia)
    const removeScenario = vi.spyOn(useScenarioComposerStore(), 'removeScenario')
    const w = mount(CaseComposer, {
      global: {
        plugins: [pinia],
        stubs: { teleport: true, ScenarioExportMenu: true, CaseComposerMeta: true },
      },
    })
    await flushPromises()

    await w.find('[data-testid="composer-delete"]').trigger('click')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledWith(
      expect.any(String), '删除场景', expect.objectContaining({ danger: true }))
    expect(removeScenario).not.toHaveBeenCalled()
    w.unmount()
  })
})

