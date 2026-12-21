/**
 * Runner 用例的公用装配(只给用例用,应用代码不引用)。
 *
 * 各份 Runner.*.test.ts 的接口桩与装配体桩按各自的用例定,留在用例
 * 文件里;这里只收与桩法无关、逐份重复的那几样:预检结果工厂、挂载
 * (内存路由 + 桩右栏面板 / 生效预览弹层)、等异步链落定、入队一条。
 */
import { expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import Runner from '@/views/Runner.vue'
import { precheckRun } from '@/api/scenario-composer'
import type { PrecheckItem, PrecheckResult } from '@/api/scenario-composer'

/** 预检结果工厂:缺省 = 「sc-1 的这个方案,通过」;覆盖项盖在上面。
 *  只给覆盖项那一种形态方案号是 default。 */
export function pc(over: Partial<PrecheckResult>): PrecheckResult
export function pc(schemeId?: string, over?: Partial<PrecheckResult>): PrecheckResult
export function pc(
  schemeIdOrOver: string | Partial<PrecheckResult> = 'default',
  over: Partial<PrecheckResult> = {},
): PrecheckResult {
  const schemeId = typeof schemeIdOrOver === 'string' ? schemeIdOrOver : 'default'
  const patch = typeof schemeIdOrOver === 'string' ? over : schemeIdOrOver
  return {
    scenarioId: 'sc-1', schemeId, found: true, schemeFound: true, schemeValid: true,
    deadDatasetIds: [], danglingEntryIds: [], unboundServices: [],
    builtinAuthShadowed: [], ...patch,
  }
}

export interface MountRunnerOptions {
  /** 桩掉右栏面板(RunConfigPanel):只看队列条 / 预检行的用例。缺省挂
   *  真面板(要的就是真面板 → 队列条 → 发起请求这条链) */
  stubPanel?: boolean
  /** 不桩生效预览弹层(缺省桩掉):要测弹层那条链的用例 */
  realPreview?: boolean
  /** 挂到文档上:要验焦点(focus 对脱离文档的元素不生效) */
  attach?: boolean
}

export function mountRunner(opts: MountRunnerOptions = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { template: '<div/>' } },
      { path: '/executions', component: { template: '<div/>' } }],
  })
  const { stubPanel = false, realPreview = false, attach = false } = opts
  return mount(Runner, {
    ...(attach ? { attachTo: document.body } : {}),
    global: {
      plugins: [router],
      stubs: stubPanel
        ? { RunConfigPanel: true, QTip: true }
        : { EffectivePreviewDialog: !realPreview, QTip: true },
    },
  })
}

/** 等到异步链落定(入队 → 预检;选中 → 装配 → 右栏面板挂载) */
export async function settled(): Promise<void> {
  for (let i = 0; i < 4; i++) await flushPromises()
}

/** 预检桩:缺省按方案回「通过」;用例要特定结论的经 impl 给(入队那一次
 *  就要走它 —— 不能在挂载后另设,那会把入队预检的桩冲掉) */
export type PrecheckImpl = (it: PrecheckItem | undefined) => PrecheckResult

/** 挂载并打开选择器(预检桩在这里设,异步链落定) */
export async function mountWithPicker(impl?: PrecheckImpl) {
  vi.mocked(precheckRun).mockImplementation(async ([it]) => [impl ? impl(it) : pc(it?.schemeId ?? 'default')])
  const w = mountRunner()
  await settled()
  await w.get('[data-testid="runner-open-picker"]').trigger('click')
  return w
}

/** 入队一条并等右栏真面板挂好(别名表也落定 —— 绑定下拉要它) */
export async function mountAndQueue(sid = 'sc-1', impl?: PrecheckImpl) {
  const w = await mountWithPicker(impl)
  await w.get(`[data-testid="runner-add-btn-${sid}"]`).trigger('click')
  await settled()
  expect(w.find('[data-testid="run-preview-open"]').exists()).toBe(true)   // 真面板在
  return w
}

/** 右栏面板桩掉的那一族(执行配置选择器 / 预检行):挂载并入队 sc-1 一条,
 *  不看右栏。给了 result 就先把预检桩设成每次回它(入队即预检一次);不给
 *  则用调用方已经设好的桩 */
export async function mountAndQueueStubbedPanel(result?: PrecheckResult) {
  if (result !== undefined) vi.mocked(precheckRun).mockResolvedValue([result])
  const w = mountRunner({ stubPanel: true })
  await flushPromises()
  await w.get('[data-testid="runner-open-picker"]').trigger('click')
  await w.get('[data-testid="runner-add-btn-sc-1"]').trigger('click')
  await flushPromises()
  return w
}
