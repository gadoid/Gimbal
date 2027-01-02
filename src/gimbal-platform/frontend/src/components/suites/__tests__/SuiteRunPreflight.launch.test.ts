/** P1-04(第八轮评审):首发执行绑定预检确认的执行配置(前端链)。

 * 预检组件把 validate 回包的 ``launch.inputCredential`` 随 run 事件交回
 * 宿主(第 4 个参数);宿主经 runSuite 的第三参(X-Suite-Precheck +
 * expectedRev)发给服务端 —— 服务端按实际输入核对,预检之后编排/配置
 * 变了 → 409 precheck_input_changed,弹窗不关、用户重新预检。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { DOMWrapper, flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'

import SuiteRunPreflight from '@/components/suites/SuiteRunPreflight.vue'
import * as suitesApi from '@/api/suites'

vi.mock('@/api/suites', () => ({
  validateSuite: vi.fn(),
  suiteErrDetail: vi.fn(() => null),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

function q(sel: string): DOMWrapper<Element> {
  const el = document.body.querySelector(sel)
  if (!el) throw new Error(`body 里找不到 ${sel}`)
  return new DOMWrapper(el)
}

const router = createRouter({
  history: createMemoryHistory(),
  routes: [{ path: '/', component: { template: '<div />' } }],
})

function baseOut(over: Record<string, unknown> = {}) {
  return {
    ok: true, mode: 'compose', unitCount: 1, estimatedRuns: 1,
    runCap: 5000, gates: 0, degraded: false, inFlight: null,
    units: [], items: [], memberSources: [],
    ...over,
  }
}

async function mountOpen() {
  const w = mount(SuiteRunPreflight, {
    props: { open: false, suiteId: 5, projectId: null, execCtxPid: null },
    global: { plugins: [router] },
  })
  await w.setProps({ open: true })
  await flushPromises()
  return w
}

describe('SuiteRunPreflight — 首发预检凭据随 run 事件(P1-04)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    document.body.innerHTML = ''
  })

  it('编排模式回包带 launch:发起事件带同一份凭据', async () => {
    const launch = { inputCredential: 'sig-abc', suiteRev: 7 }
    vi.mocked(suitesApi.validateSuite).mockResolvedValue(
      baseOut({ launch }) as suitesApi.ValidateOut)
    const w = await mountOpen()
    await q('[data-testid="suite-preflight-run"]').trigger('click')
    const ev = w.emitted('run')?.[0]
    expect(ev?.[0]).toBe('personal')
    expect(ev?.[3]).toEqual(launch)
    w.unmount()
  })

  it('回包无 launch(聚合/旧后端):发起事件 precheck = undefined', async () => {
    vi.mocked(suitesApi.validateSuite).mockResolvedValue(
      baseOut() as suitesApi.ValidateOut)
    const w = await mountOpen()
    await q('[data-testid="suite-preflight-run"]').trigger('click')
    const ev = w.emitted('run')?.[0]
    expect(ev?.[3]).toBeUndefined()
    w.unmount()
  })
})
