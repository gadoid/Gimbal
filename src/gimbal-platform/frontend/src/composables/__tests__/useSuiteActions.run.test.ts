/**
 * useSuiteActions.onPreflightRun —— 运行预检交回的逐单元临时调整随发起
 * (第五步 5-4;后端 5-3 台账 §3.185):有调整才带 participantOverrides
 * (键 = 单元 ref / 成员 scenarioId),没有就不带这个键 —— 与此前的请求体
 * 逐字节相同;与凭证来源、试跑控制(control)并存。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import * as suitesApi from '@/api/suites'
import { useSuiteActions } from '@/composables/useSuiteActions'
import type { ParticipantOverride } from '@/api/runs'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

const ORCH = { executionId: 9, batchId: 'suite-7-x', mode: 'compose', units: 2, estimatedRuns: 2 }

async function setup() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }],
  })
  await router.push('/')
  await router.isReady()
  let actions!: ReturnType<typeof useSuiteActions>
  const Host = defineComponent({
    setup() {
      actions = useSuiteActions()
      return () => h('div')
    },
  })
  const w = mount(Host, { global: { plugins: [router] } })
  actions.preflightId.value = 7
  return { actions, w }
}

describe('useSuiteActions · 发起带逐单元的临时调整', () => {
  beforeEach(() => { vi.restoreAllMocks() })

  it('没有调整:请求体不带 participantOverrides(与此前逐字节相同)', async () => {
    vi.spyOn(suitesApi, 'runSuite').mockResolvedValue(ORCH)
    const { actions, w } = await setup()
    await actions.onPreflightRun('personal', { control: { toNode: 'b' } })
    expect(suitesApi.runSuite).toHaveBeenCalledWith(7, { toNode: 'b', credentialSource: 'personal' }, undefined)
    expect(actions.preflightOpen.value).toBe(false)
    w.unmount()
  })

  it('有调整:随发起带同一个键;空表不带', async () => {
    vi.spyOn(suitesApi, 'runSuite').mockResolvedValue(ORCH)
    const { actions, w } = await setup()
    const ov: Record<string, ParticipantOverride[]> = { a: [{ key: 'maker', service: 'svc', identity: 't1' }] }
    await actions.onPreflightRun(undefined, { participantOverrides: ov })
    expect(suitesApi.runSuite).toHaveBeenCalledWith(7, { participantOverrides: ov }, undefined)
    vi.mocked(suitesApi.runSuite).mockClear()
    await actions.onPreflightRun('project', { participantOverrides: {} })
    expect(suitesApi.runSuite).toHaveBeenCalledWith(7, { credentialSource: 'project' }, undefined)
    await flushPromises()
    w.unmount()
  })
})
