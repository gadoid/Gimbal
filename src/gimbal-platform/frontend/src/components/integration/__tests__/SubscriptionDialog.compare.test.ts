/**
 * SubscriptionDialog — 重新确认时顶部列出「变了哪几项」(页面稿 P14;第五步
 * 5-6;迁移 0085)。打开时与摘要并行取订阅比对(GET subscription/compare):
 * 已订阅且与上次确认不一致 → 顶部清单只列「变了」的组块、两侧短句并列;
 * 当前条件算不出 → 提示核对摘要;旧订阅没有分项记录 → 一句说明;首订
 * (未订阅)/ 读不到比对 → 不画,摘要与确认照常。
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import SubscriptionDialog from '@/components/integration/SubscriptionDialog.vue'
import * as integrationApi from '@/api/integration'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

const CONFIRMATION = {
  triggerCron: '*/5 * * * *',
  resultPolicy: 'latest',
  targetSystem: '',
  outputMapping: {},
  stateMapping: {},
  credentialSource: 'project',
  schemeChoice: 'default',
  schemeId: null,
}

function summary() {
  return {
    fingerprint: 'fp-1',
    confirmation: { ...CONFIRMATION },
    schemeUid: null,
    steps: [{ service: 'jira-svc', method: 'GET', path: '/x', readonly: true }],
    authAliases: ['jira-svc'],
    baseUrls: { 'jira-svc': 'http://jira' },
    datasetName: null,
    cron: '*/5 * * * *',
    execConfig: null,
    crossEnvSwap: null,
  }
}

const SCEN_OLD = { steps: 1, plate: { jira: '1.0#1' } }
const SCEN_NEW = { steps: 1, plate: { jira: '1.0#2' } }

const SAME = {
  subscribed: true, recorded: true, matches: true,
  current: { resolvable: true, fingerprint: 'fp-1', reason: null },
  consentedAt: '2026-12-29T01:14:00Z',
  holder: { id: 7, name: 'm', prevId: null, prevName: null, movedAt: null },
  latestExecution: null,
  blocks: [
    { key: 'scenario', label: '场景内容', state: 'same', confirmed: SCEN_OLD, current: SCEN_OLD },
    { key: 'cron', label: '触发周期', state: 'same', confirmed: '*/5 * * * *', current: '*/5 * * * *' },
  ],
}

const CHANGED = {
  ...SAME, matches: false,
  blocks: [
    { key: 'scenario', label: '场景内容', state: 'changed', confirmed: SCEN_OLD, current: SCEN_NEW },
    { key: 'cron', label: '触发周期', state: 'same', confirmed: '*/5 * * * *', current: '*/5 * * * *' },
    { key: 'participants', label: '参与者映射', state: 'changed', confirmed: null, current: { maker: 'maker-zhang' } },
  ],
}

const NOT_SUBSCRIBED = {
  ...SAME, subscribed: false, recorded: false, matches: false,
  current: null, consentedAt: null, holder: null, blocks: [],
}

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(integrationApi, 'fetchSubscriptionSummary').mockResolvedValue(summary() as never)
  vi.spyOn(integrationApi, 'fetchSubscriptionCompare').mockResolvedValue(SAME as never)
})

async function mountOpen() {
  // watch(open) 不带 immediate —— 挂载后再开窗,模拟宿主置位
  const w = mount(SubscriptionDialog, {
    props: { open: false, taskId: 9, projectCredentialsAvailable: true },
  })
  await w.setProps({ open: true })
  await flushPromises()
  return w
}

describe('重新确认时顶部列出「变了哪几项」', () => {
  it('与上次确认相比有变化:清单只列变了的组块,两侧短句并列;摘要与确认照常', async () => {
    vi.spyOn(integrationApi, 'fetchSubscriptionCompare').mockResolvedValue(CHANGED as never)
    const w = await mountOpen()
    expect(integrationApi.fetchSubscriptionCompare).toHaveBeenCalledWith(9)
    const box = w.find('[data-testid="sub-changed"]')
    expect(box.exists()).toBe(true)
    expect(box.text()).toContain('与你上次确认相比,有 2 项变了')
    const lines = box.findAll('li').map((li) => li.text())
    expect(lines).toEqual([
      '场景内容:jira 1.0#1 · 1 步 → jira 1.0#2 · 1 步',
      '参与者映射:— → maker→maker-zhang',
    ])
    // 一致的组块不进清单;摘要仍渲染、确认可点
    expect(box.text()).not.toContain('触发周期')
    expect(w.find('[data-testid="sub-steps"]').exists()).toBe(true)
    expect(w.find('[data-testid="sub-confirm"]').attributes('disabled')).toBeUndefined()
  })

  it('与上次确认一致:不画清单', async () => {
    const w = await mountOpen()
    expect(w.find('[data-testid="sub-changed"]').exists()).toBe(false)
    expect(w.find('[data-testid="sub-unresolved"]').exists()).toBe(false)
    expect(w.find('[data-testid="sub-unrecorded"]').exists()).toBe(false)
  })

  it('当前条件算不出:提示核对摘要,不说「变了」', async () => {
    vi.spyOn(integrationApi, 'fetchSubscriptionCompare').mockResolvedValue({
      ...SAME, matches: false,
      current: { resolvable: false, fingerprint: null, reason: 'scenario_missing' },
      blocks: SAME.blocks.map((b) => ({ ...b, state: 'unresolved', current: null })),
    } as never)
    const w = await mountOpen()
    expect(w.find('[data-testid="sub-changed"]').exists()).toBe(false)
    expect(w.find('[data-testid="sub-unresolved"]').text()).toContain('当前条件算不出来')
  })

  it('旧订阅没有分项记录:一句说明,不说「变了」', async () => {
    vi.spyOn(integrationApi, 'fetchSubscriptionCompare').mockResolvedValue({
      ...SAME, recorded: false,
      blocks: SAME.blocks.map((b) => ({ ...b, state: 'unrecorded', confirmed: null })),
    } as never)
    const w = await mountOpen()
    expect(w.find('[data-testid="sub-changed"]').exists()).toBe(false)
    expect(w.find('[data-testid="sub-unrecorded"]').text()).toContain('旧版本确认')
  })

  it('首订(未订阅):不画;比对读不到:摘要与确认照常', async () => {
    vi.spyOn(integrationApi, 'fetchSubscriptionCompare').mockResolvedValue(NOT_SUBSCRIBED as never)
    let w = await mountOpen()
    expect(w.find('[data-testid="sub-changed"]').exists()).toBe(false)
    expect(w.find('[data-testid="sub-unrecorded"]').exists()).toBe(false)
    w.unmount()

    vi.spyOn(integrationApi, 'fetchSubscriptionCompare').mockRejectedValue(new Error('503'))
    w = await mountOpen()
    expect(w.find('[data-testid="sub-changed"]').exists()).toBe(false)
    expect(w.find('[data-testid="sub-err"]').exists()).toBe(false)
    expect(w.find('[data-testid="sub-steps"]').exists()).toBe(true)
    expect(w.find('[data-testid="sub-confirm"]').attributes('disabled')).toBeUndefined()
  })

  it('换一个任务再开:上一个任务晚到的比对与摘要不落进这个任务的确认面', async () => {
    // 同一个弹窗实例会服务多个任务(宿主换 taskId 不重挂载):任务 9 的两个
    // 请求在途时关掉、换任务 10 再开 —— 9 的回包此后才到
    const cmpA = deferred<typeof CHANGED>()
    const sumA = deferred<ReturnType<typeof summary>>()
    vi.spyOn(integrationApi, 'fetchSubscriptionCompare')
      .mockReturnValueOnce(cmpA.promise as never)
      .mockResolvedValue(SAME as never)
    vi.spyOn(integrationApi, 'fetchSubscriptionSummary')
      .mockReturnValueOnce(sumA.promise as never)
      .mockResolvedValue({ ...summary(), fingerprint: 'fp-B' } as never)
    const subscribe = vi.spyOn(integrationApi, 'subscribeIntegrationTask')
      .mockResolvedValue(undefined as never)
    const w = mount(SubscriptionDialog, {
      props: { open: false, taskId: 9, projectCredentialsAvailable: true },
    })
    await w.setProps({ open: true })
    await w.setProps({ open: false })
    await w.setProps({ taskId: 10 })
    await w.setProps({ open: true })
    await flushPromises()
    cmpA.resolve(CHANGED)
    sumA.resolve(summary())
    await flushPromises()
    // 不是 A 的「有 2 项变了」;确认带的是任务 10 的指纹
    expect(w.find('[data-testid="sub-changed"]').exists()).toBe(false)
    expect(w.find('[data-testid="sub-steps"]').exists()).toBe(true)
    await w.find('[data-testid="sub-confirm"]').trigger('click')
    await flushPromises()
    expect(subscribe).toHaveBeenCalledTimes(1)
    expect(subscribe.mock.calls[0][0]).toBe(10)
    expect(subscribe.mock.calls[0][2]).toBe('fp-B')
    w.unmount()
  })
})

describe('确认撞 409 consent_stale(2026-12-29 评审 P2)', () => {
  const stale = () => Object.assign(new Error('stale'), {
    response: { data: { detail: { code: 'consent_stale' } } },
  }) as never

  it('摘要与比对同步重取:旧的「变了哪几项」不残留;重新核对后确认成功', async () => {
    vi.spyOn(integrationApi, 'fetchSubscriptionCompare')
      .mockResolvedValueOnce(CHANGED as never)     // 打开:变了 2 项
      .mockResolvedValueOnce(SAME as never)        // stale 后重取:一致
    const subscribe = vi.spyOn(integrationApi, 'subscribeIntegrationTask')
      .mockRejectedValueOnce(stale())
      .mockResolvedValue(undefined as never)
    const w = await mountOpen()
    expect(w.find('[data-testid="sub-changed"]').exists()).toBe(true)
    await w.find('[data-testid="sub-confirm"]').trigger('click')
    await flushPromises()
    expect(integrationApi.fetchSubscriptionSummary).toHaveBeenCalledTimes(2)
    expect(integrationApi.fetchSubscriptionCompare).toHaveBeenCalledTimes(2)
    expect(w.find('[data-testid="sub-changed"]').exists()).toBe(false)     // 旧差异不残留
    expect(w.find('[data-testid="sub-err"]').text()).toContain('模板内容已变更')
    await w.find('[data-testid="sub-confirm"]').trigger('click')
    await flushPromises()
    expect(subscribe).toHaveBeenCalledTimes(2)
    w.unmount()
  })

  it('重取时比对读不到:明说「没有列差异不等于没变」,不只刷新摘要了事', async () => {
    vi.spyOn(integrationApi, 'fetchSubscriptionCompare')
      .mockResolvedValueOnce(CHANGED as never)
      .mockRejectedValue(new Error('503'))
    vi.spyOn(integrationApi, 'subscribeIntegrationTask')
      .mockRejectedValueOnce(stale())
      .mockResolvedValue(undefined as never)
    const w = await mountOpen()
    await w.find('[data-testid="sub-confirm"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="sub-changed"]').exists()).toBe(false)
    expect(w.find('[data-testid="sub-compare-unavailable"]').text()).toContain('不等于没变')
    expect(w.find('[data-testid="sub-err"]').text()).toContain('比对读不到')
    w.unmount()
  })

  it('打开时比对就读不到:同样说一声;摘要与确认照常、不出错误条', async () => {
    vi.spyOn(integrationApi, 'fetchSubscriptionCompare').mockRejectedValue(new Error('503'))
    const w = await mountOpen()
    expect(w.find('[data-testid="sub-compare-unavailable"]').text()).toContain('不等于没变')
    expect(w.find('[data-testid="sub-err"]').exists()).toBe(false)
    expect(w.find('[data-testid="sub-steps"]').exists()).toBe(true)
    expect(w.find('[data-testid="sub-confirm"]').attributes('disabled')).toBeUndefined()
    w.unmount()
  })
})

function deferred<T>() {
  let resolve!: (v: T) => void
  const promise = new Promise<T>((res) => { resolve = res })
  return { promise, resolve }
}
