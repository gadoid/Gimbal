import { mount, flushPromises } from '@vue/test-utils'
import { vi, beforeEach, afterEach, expect, it } from 'vitest'
import type { PrecheckItem, PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import { precheckRun, runScenario } from '@/api/scenario-composer'
import { get, listExecutions } from '@/api/executions'
import { ApiError } from '@/api/httpError'
import { execContract } from '@/utils/exec-contract'
import { copyText } from '@/utils/clipboard'
import { confirmAction } from '@/utils/confirmAction'
import SchemeBatchPanel from '@/components/schemes/SchemeBatchPanel.vue'
import { useRunnerQueue } from '@/composables/useRunnerQueue'
import { effectScope, ref } from 'vue'

vi.mock('@/utils/clipboard', () => ({ copyText: vi.fn() }))
vi.mock('@/api/http', () => ({ default: {} }))
vi.mock('@/utils/confirmAction', () => ({ confirmAction: vi.fn() }))
vi.mock('@/api/executions', () => ({ listExecutions: vi.fn(), get: vi.fn() }))
vi.mock('@/api/scenario-composer', () => ({
  precheckRun: vi.fn(), runScenario: vi.fn(),
  listRunSchemes: vi.fn(async () => [scheme(1)]),
}))
vi.mock('@/utils/toast', () => ({ toast: { success: vi.fn(), warning: vi.fn() } }))

function scheme(i: number): SchemeV2 {
  return { schemeId: 'rs-' + i, name: '方案' + i, schemeUid: 'uid-' + i, revision: i,
    compatKind: 'new', isDefault: false, serviceBindings: {},
    dataSetSelection: [{ datasetId: 'ds-' + i, rowIndexes: [i] }],
    injectionEntryIds: ['inj-' + i], options: { n_runs: i, parallel: i, step_to: i } }
}
const check = vi.mocked(precheckRun)
const run = vi.mocked(runScenario)
const over = { key: 'sale', service: 'svc', identity: 'A' }
function result(item: PrecheckItem, patch: Partial<PrecheckResult> = {}): PrecheckResult {
  return { scenarioId: item.scenarioId, schemeId: item.schemeId,
    schemeFound: true, schemeValid: true, found: true,
    resourceVersion: '3.1/-+c7.2', scenarioRevision: 0,
    inputCredential: 'token-' + item.schemeId + '-' + check.mock.calls.length,
    execConfigId: item.execConfigId ?? 3, execConfigSource: item.execConfigId ? 'project' : 'project_default',
    participantOverrides: (item.participantOverrides ?? []).map(o => ({ ...o, display: '', label: '', originalIdentity: null })),
    batchFacts: { rowCount: 1, injectionCount: 1, totalRuns: 1, credentialSource: item.credentialSource ?? 'personal' },
    unboundServices: [], deadDatasetIds: [], danglingEntryIds: [], ...patch }
}
const tid = (name: string) => '[data-testid="batch-' + name + '"]'
const schemes = [scheme(1), scheme(2), scheme(3), { ...scheme(4), compatKind: 'compat' as const }]
async function open() {
  const w = mount(SchemeBatchPanel, { props: { scenarioId: 'sc-1', schemes, workingChoice: '',
    personal: [], project: [], choice: '', credentialSource: 'personal', overrides: [], projectId: 1, disabled: false } })
  for (const i of [1, 2, 3]) await w.get(tid('pick-rs-' + i)).setValue(true)
  return w
}
type Panel = Awaited<ReturnType<typeof open>>
async function click(w: Panel, key: string) {
  await w.get(tid(key)).trigger('click')
  await flushPromises()
}
async function button(w: Panel, text: string) {
  await w.findAll('button').find(b => b.text() === text)!.trigger('click')
  await flushPromises()
}
beforeEach(() => {
  vi.resetAllMocks()
  execContract.enabled = true
  execContract.schemeBatch = true
  vi.mocked(confirmAction).mockResolvedValue(true)
  check.mockImplementation(async items => items.map(i => result(i)))
  run.mockImplementation(async () => ({ runId: 'r', executionId: 10 + run.mock.calls.length }))
})
afterEach(() => { execContract.enabled = false; execContract.schemeBatch = false })

it('同场景三条共用当前执行条件，方案、输入凭据、数据和注入各自独立，重复点击只发一次', async () => {
  const w = await open()
  expect(w.get(tid('pick-rs-4')).attributes('disabled')).toBeDefined()
  await w.setProps({ choice: '3', credentialSource: 'project', overrides: [over] })
  await click(w, 'review')
  expect(w.text()).toContain('预计执行 3 次')
  await Promise.all([click(w, 'run'), click(w, 'run')])
  expect(check).toHaveBeenCalledTimes(2)
  expect(run).toHaveBeenCalledTimes(3)
  const calls = run.mock.calls.map(([r]) => r)
  expect(new Set(calls.map(r => r.clientRef)).size).toBe(3)
  expect(new Set(calls.map(r => r.batchId)).size).toBe(1)
  for (const [j, r] of calls.entries()) {
    const i = j + 1
    expect(check.mock.calls[1][0][j]).toMatchObject({ schemeBatch: true,
      expectedSchemeUid: 'uid-' + i, expectedRevision: i, participantOverrides: [over], execConfigId: 3 })
    expect(r).toMatchObject({ scenarioId: 'sc-1', schemeId: 'rs-' + i, expectedSchemeUid: 'uid-' + i,
      expectedRevision: i, execConfigContract: 'v2', expectedScenarioRevision: 0,
      expectedResourceVersion: '3.1/-+c7.2', inputCredential: 'token-rs-' + i + '-2',
      credentialSource: 'project', execConfigId: 3, participantOverrides: [over],
      dataSetSelection: scheme(i).dataSetSelection, injectionEntryIds: ['inj-' + i] })
    expect(r.runOptions?.n_runs ?? 1).toBe(i)
    expect(r.runOptions?.parallel ?? 1).toBe(i)
    expect(r.runOptions?.step_to).toBe(i)
    expect(w.text()).toContain('执行 #' + (10+i))
  }
  expect(w.find(tid('run')).exists()).toBe(false)
})

it.each([
  ['场景变动', { scenarioRevision: 1 }], ['默认变动', { execConfigId: 4 }],
  ['同一行换来源', { execConfigSource: 'project' }], ['引用组合变动', { resourceVersion: '3.1/-+c7.3' }],
  ['缺场景版本', { scenarioRevision: null }], ['缺资源版本', { resourceVersion: null }],
  ['缺输入凭据', { inputCredential: '' }], ['未扫行', { batchFacts: null }],
  ['预检中断', { checkError: { code: 'incomplete' } }], ['预检不通过', { schemeValid: false }],
  ['回包错序', { schemeId: 'rs-1' }], ['缺条目', null],
] as const)('发起前末次复核有一条异常，整批零发起 · %s', async (_, patch) => {
  const w = await open()
  await click(w, 'review')
  check.mockImplementationOnce(async items => patch
    ? items.map((x, i) => result(x, i === 1 ? patch : {})) : [])
  await click(w, 'run')
  expect(check).toHaveBeenCalledTimes(2)
  expect(run).not.toHaveBeenCalled()
})

it('全批一起切默认也须先看新结果，确认前不发起', async () => {
  const w = await open()
  await click(w, 'review')
  check.mockImplementation(async items => items.map(i => result(i, { execConfigId: 4 })))
  await click(w, 'run')
  expect(run).not.toHaveBeenCalled()
  expect(w.text()).toContain('请确认后再启动')
  await click(w, 'run')
  expect(run).toHaveBeenCalledTimes(3)
})

it('只运行通过项须主动缩小勾选、重检、确认，取消保留选择', async () => {
  const w = await open()
  check.mockImplementation(async items => items.map(i => result(i, { schemeValid: i.schemeId !== 'rs-2' })))
  await click(w, 'review')
  await click(w, 'run')
  expect(run).not.toHaveBeenCalled()
  await click(w, 'passed')
  expect(w.get(tid('run')).attributes('disabled')).toBeDefined()
  await click(w, 'review')
  vi.mocked(confirmAction).mockResolvedValueOnce(false)
  await click(w, 'run')
  expect(run).not.toHaveBeenCalled()
  await click(w, 'run')
  expect(run.mock.calls.map(([r]) => r.schemeId)).toEqual(['rs-1', 'rs-3'])
  expect(check).toHaveBeenCalledTimes(3)
})

it.each([
  { choice: '3' }, { credentialSource: 'project' as const }, { overrides: [over] },
  { disabled: true }, { schemes: [scheme(1), { ...scheme(2), schemeUid: 'rebuilt' }, scheme(3)] },
])('输入变化立即丢弃在途结果 %j', async patch => {
  let finish!: () => void
  check.mockImplementationOnce(items => new Promise(resolve => { finish = () => resolve(items.map(i => result(i))) }))
  const w = await open()
  await click(w, 'review')
  await w.setProps(patch)
  finish()
  await flushPromises()
  expect(w.get(tid('run')).attributes('disabled')).toBeDefined()
  if ('schemes' in patch) expect(w.text()).toContain('已勾选 0 项')
  expect(run).not.toHaveBeenCalled()
})

it('第二条超时停发，空记录不放行，按批次与条目对账后仅单独重检第三条', async () => {
  const w = await open()
  run.mockResolvedValueOnce({ runId: 'a', executionId: 11 }).mockRejectedValueOnce(new Error('超时'))
  await click(w, 'review')
  await click(w, 'run')
  expect(run).toHaveBeenCalledTimes(2)
  expect(w.text()).toContain('执行 #11')
  expect(w.text()).toContain('结果不明')
  expect(w.text()).toContain('未发送')
  vi.mocked(listExecutions).mockResolvedValueOnce({ items: [] } as never)
  await button(w, '核对执行记录')
  await button(w, '单独重检并发起')
  expect(run).toHaveBeenCalledTimes(2)
  const { batchId, clientRef } = run.mock.calls[1][0]
  expect(listExecutions).toHaveBeenCalledWith({ batchId, clientRef })
  vi.mocked(listExecutions).mockResolvedValue({ items: [{ id: 12, scenario_id: 'sc-1',
    batch_id: batchId, configSummary: { schemeId: 'rs-2' } }] } as never)
  vi.mocked(get).mockResolvedValueOnce({ client_ref: 'wrong' } as never)
  await button(w, '核对执行记录')
  expect(w.text()).toContain('结果不明')
  vi.mocked(get).mockResolvedValueOnce({ client_ref: clientRef } as never)
  await button(w, '核对执行记录')
  expect(w.text()).toContain('执行 #12')
  await button(w, '单独重检并发起')
  expect(run).toHaveBeenCalledTimes(3)
  expect(run.mock.calls[2][0].schemeId).toBe('rs-3')
  expect(run.mock.calls[2][0].batchId).not.toBe(batchId)
})

it('第二条 409 立即停发，不把已受理项带进重试', async () => {
  const w = await open()
  run.mockResolvedValueOnce({ runId: 'a', executionId: 11 }).mockRejectedValueOnce(
    new ApiError(409, 'precheck_input_changed', '场景版本变了'))
  await click(w, 'review')
  await click(w, 'run')
  expect(w.text()).toContain('场景版本变了')
  expect(run).toHaveBeenCalledTimes(2)
  await button(w, '单独重检并发起')
  expect(run.mock.calls.map(([r]) => r.schemeId)).toEqual(['rs-1', 'rs-2', 'rs-2'])
})

it('普通跨场景队列保留逐条放行，不请求多方案预检', async () => {
  const scope = effectScope()
  const q = scope.run(() => useRunnerQueue({ execConfigId: ref(''), scenarioNameOf: x => x, onAllLaunched: vi.fn() }))!
  check.mockImplementation(async items => items.map(i => result(i, { schemeValid: i.scenarioId !== 'sc-2' })))
  await q.addToQueue('sc-1')
  await q.addToQueue('sc-2')
  await flushPromises()
  await q.launchQueue()
  expect(run.mock.calls.map(([r]) => r.scenarioId)).toEqual(['sc-1'])
  expect(q.queue.value.map(r => r.scenarioId)).toEqual(['sc-2'])
  expect(check.mock.calls.every(([items]) => !items[0].schemeBatch)).toBe(true)
  scope.stop()
})

it('第一条请求在途时工作选择变化，保留受理编号并停止余项', async () => {
  const w = await open()
  let finish!: () => void
  run.mockImplementationOnce(() => new Promise(resolve => {
    finish = () => resolve({ runId: 'a', executionId: 99 })
  }))
  await click(w, 'review')
  await click(w, 'run')
  await w.setProps({ choice: '4' })
  finish()
  await flushPromises()
  expect(run).toHaveBeenCalledTimes(1)
  expect(w.text()).toContain('执行 #99')
  expect(w.text()).toContain('已停止后续发起')
})

it('服务端实际池或生效调整与请求不符时不发起', async () => {
  const w = await open()
  await w.setProps({ overrides: [over] })
  check.mockImplementationOnce(async items => items.map((i, j) => {
    const p = result(i)
    if (j === 1) p.batchFacts!.credentialSource = 'project'
    if (j === 2) p.participantOverrides = []
    return p
  }))
  await click(w, 'review')
  expect(w.text()).toContain('已通过 1 / 3')
  await click(w, 'run')
  expect(run).not.toHaveBeenCalled()
})

it('超过二十项时分段预检，末段缺证据也不会先发前二十项', async () => {
  const w = await open()
  await w.setProps({ schemes: Array.from({ length: 21 }, (_, i) => scheme(i + 1)) })
  for (let i = 4; i <= 21; i++) await w.get(tid('pick-rs-' + i)).setValue(true)
  await click(w, 'review')
  expect(check.mock.calls.map(([items]) => items.length)).toEqual([20, 1])
  check.mockImplementation(async items => items.map(i => result(i,
    i.schemeId === 'rs-21' ? { resourceVersion: null } : {})))
  await click(w, 'run')
  expect(check.mock.calls.map(([items]) => items.length)).toEqual([20, 1, 20, 1])
  expect(run).not.toHaveBeenCalled()
})


it('发送中刷新按用户、项目和场景恢复回执，核对前不重复提交', async () => {
  const panel = (userId = 7, projectId = 1, scenarioId = 'sc-1') => mount(SchemeBatchPanel, {
    props: { userId, projectId, scenarioId, schemes, workingChoice: '', personal: [], project: [],
      choice: '', credentialSource: 'personal', overrides: [], disabled: false },
  })
  const w = panel()
  for (const i of [1, 2, 3]) await w.get(tid('pick-rs-' + i)).setValue(true)
  run.mockResolvedValueOnce({ runId: 'a', executionId: 11 })
    .mockImplementationOnce(() => new Promise(() => {}))
  await click(w, 'review')
  await click(w, 'run')
  const { batchId, clientRef } = run.mock.calls[1][0]
  w.unmount()
  for (const other of [panel(8), panel(7, 2), panel(7, 1, 'sc-2')]) {
    expect(other.find(tid('review')).exists()).toBe(true)
    other.unmount()
  }
  const restored = panel()
  expect(restored.text()).toContain('执行 #11')
  expect(restored.text()).toContain('结果不明')
  expect(restored.text()).toContain('未发送')
  await button(restored, '单独重检并发起')
  expect(run).toHaveBeenCalledTimes(2)
  vi.mocked(listExecutions).mockResolvedValueOnce({ items: [{ id: 12, scenario_id: 'sc-1',
    batch_id: batchId, configSummary: { schemeId: 'rs-2' } }] } as never)
  vi.mocked(get).mockResolvedValueOnce({ client_ref: clientRef } as never)
  await button(restored, '核对执行记录')
  expect(restored.text()).toContain('执行 #12')
  await button(restored, '结束本批并清空勾选')
  restored.unmount()
  const clean = panel()
  expect(clean.find(tid('review')).exists()).toBe(true)
  clean.unmount()
})


it('查不到记录时可人工结束，刷新后仍能核对旧条目，不能自动补发', async () => {
  const panel = (userId = 37) => mount(SchemeBatchPanel, {
    props: { userId, projectId: 5, scenarioId: 'sc-1', schemes, workingChoice: '', personal: [],
      project: [], choice: '', credentialSource: 'personal', overrides: [], disabled: false },
  })
  const w = panel()
  await w.get(tid('pick-rs-1')).setValue(true)
  run.mockRejectedValueOnce(new Error('network offline'))
  await click(w, 'review')
  await click(w, 'run')
  const { batchId, clientRef } = run.mock.calls[0][0]
  vi.mocked(listExecutions).mockResolvedValue({ items: [] } as never)
  for (let i = 0; i < 3; i++) await button(w, '核对执行记录')
  vi.mocked(confirmAction).mockResolvedValueOnce(false)
  await button(w, '结束本批并保留待核对记录')
  expect(w.find(tid('review')).exists()).toBe(false)
  await button(w, '结束本批并保留待核对记录')
  expect(w.find(tid('review')).exists()).toBe(true)
  w.unmount()
  const other = panel(38)
  expect(other.find(tid('archive')).exists()).toBe(false)
  other.unmount()
  const restored = panel()
  expect(restored.get(tid('archive')).text()).toContain(clientRef)
  await button(restored, '核对历史记录')
  expect(restored.get(tid('archive')).text()).toContain('结果不明')
  vi.mocked(listExecutions).mockResolvedValueOnce({ items: [{ id: 23, scenario_id: 'sc-1',
    batch_id: batchId, configSummary: { schemeId: 'rs-1' } }] } as never)
  vi.mocked(get).mockResolvedValueOnce({ client_ref: clientRef } as never)
  await button(restored, '核对历史记录')
  expect(restored.text()).toContain('执行 #23')
  await button(restored, '清除已核实记录')
  expect(restored.find(tid('archive')).exists()).toBe(false)
  expect(run).toHaveBeenCalledTimes(1)
  restored.unmount()
})


it('归档配额不足时保留活动回执，刷新后能复制、重试归档及在关停后对账', async () => {
  const panel = (enabled = true) => mount(SchemeBatchPanel, {
    props: { userId: 71, projectId: 5, scenarioId: 'sc-1', schemes, workingChoice: '', personal: [],
      project: [], choice: '', credentialSource: 'personal', overrides: [], disabled: false,
      entries: { schemeBatch: enabled, contractV2: enabled, schemeEdit: true } },
  })
  const w = panel()
  await w.get(tid('pick-rs-1')).setValue(true)
  run.mockRejectedValueOnce(new Error('offline'))
  await click(w, 'review')
  await click(w, 'run')
  const { batchId, clientRef } = run.mock.calls[0][0]
  const original = Storage.prototype.setItem
  const write = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(function (this: Storage, k, v) {
    if (k.endsWith(':archive')) throw new DOMException('full', 'QuotaExceededError')
    original.call(this, k, v)
  })
  try {
    await button(w, '结束本批并保留待核对记录')
    expect(w.text()).toContain('归档失败')
    expect(w.find(tid('archive')).exists()).toBe(false)
    expect(w.find(tid('review')).exists()).toBe(false)
    vi.mocked(copyText).mockResolvedValueOnce(true)
    await button(w, '复制对账编号')
    expect(copyText).toHaveBeenCalledWith(`batchId=${batchId} clientRef=${clientRef}`)
  } finally {
    write.mockRestore()
    w.unmount()
  }
  const restored = panel()
  expect(restored.text()).toContain('结果不明')
  await button(restored, '结束本批并保留待核对记录')
  expect(restored.get(tid('archive')).text()).toContain(clientRef)
  restored.unmount()
  const closed = panel(false)
  expect(closed.find(tid('review')).exists()).toBe(false)
  expect(closed.text()).toContain('仅可核对已有记录')
  vi.mocked(listExecutions).mockResolvedValueOnce({ items: [{ id: 54, scenario_id: 'sc-1',
    batch_id: batchId, configSummary: { schemeId: 'rs-1' } }] } as never)
  vi.mocked(get).mockResolvedValueOnce({ client_ref: clientRef } as never)
  await button(closed, '核对历史记录')
  expect(closed.text()).toContain('执行 #54')
  // P1-4(评审 2026-12-31):关闭入口后收尾不锁死 —— 「清除已核实记录」
  // 是归档对账的一部分(51217b25「支持关闭入口后的只读对账」),入口
  // 关着也要能用;关的是新发起,不是收尾。
  expect(closed.text()).toContain('清除已核实记录')
  expect(run).toHaveBeenCalledTimes(1)
  closed.unmount()
})

it('入口中途关闭后,活动回执的收尾与清除不被锁死(P1-4)', async () => {
  const panel = (enabled: boolean) => mount(SchemeBatchPanel, {
    props: { userId: 91, projectId: 5, scenarioId: 'sc-1', schemes, workingChoice: '', personal: [],
      project: [], choice: '', credentialSource: 'personal', overrides: [], disabled: false,
      entries: { schemeBatch: enabled, contractV2: enabled, schemeEdit: true } },
  })
  // 开着时发起一批,第二条结果不明
  const w = panel(true)
  await w.get(tid('pick-rs-1')).setValue(true)
  run.mockRejectedValueOnce(new Error('offline'))
  await click(w, 'review')
  await click(w, 'run')
  expect(w.text()).toContain('结果不明')
  // 入口关闭(管理员把项目移出清单 / .env 改了重启):收尾必须仍可用
  await w.setProps({ entries: { schemeBatch: false, contractV2: false, schemeEdit: true } })
  await button(w, '结束本批并保留待核对记录')
  expect(w.find(tid('archive')).text()).toContain('结果不明')
  expect(run).toHaveBeenCalledTimes(1)      // 不再发起新批
  await button(w, '核对历史记录')
  expect(w.find(tid('archive')).exists()).toBe(true)
  // 归档里查实后,清除入口在关闭态同样可用
  vi.mocked(listExecutions).mockResolvedValueOnce({ items: [{ id: 61, scenario_id: 'sc-1',
    batch_id: run.mock.calls[0][0].batchId, configSummary: { schemeId: 'rs-1' } }] } as never)
  vi.mocked(get).mockResolvedValueOnce({ client_ref: run.mock.calls[0][0].clientRef } as never)
  await button(w, '核对历史记录')
  expect(w.text()).toContain('执行 #61')
  await button(w, '清除已核实记录')
  expect(w.find(tid('archive')).exists()).toBe(false)
  w.unmount()
})
