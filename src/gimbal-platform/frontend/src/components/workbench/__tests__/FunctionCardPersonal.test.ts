/** FunctionCard — 个人侧 W2/W3:未订阅订阅入口 / 待确认与本人暂停
 * 恢复入口 / 凭证角标跳转「我的凭证」定位缺失别名。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { ref } from 'vue'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import FunctionCard from '@/components/workbench/FunctionCard.vue'
import {
  cardSizeKey, workbenchCardDefKey, type WorkbenchCardDef,
} from '../registry'
import * as api from '@/api/integration'

vi.mock('@/api/integration', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/integration')>()
  return {
    ...actual,
    fetchFunctionCards: vi.fn(),
    runIntegrationTask: vi.fn(),
    resumeMySubscription: vi.fn(),
    pauseMySubscription: vi.fn(),
    subscribeIntegrationTask: vi.fn(),
    fetchSubscriptionSummary: vi.fn(),
    integrationErr: vi.fn((e: unknown) => String(e)),
  }
})
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

const DEF: WorkbenchCardDef = {
  id: 'fn:9', title: '个人功能', accent: 'gold',
  component: () => Promise.resolve(FunctionCard),
}

// 0071 确认契约:摘要回显即确认值,提交单次 (id, confirmation, expectedFingerprint)
const CONFIRMATION = {
  triggerCron: '*/5 * * * *', resultPolicy: 'latest', targetSystem: '',
  outputMapping: {}, stateMapping: {}, credentialSource: 'personal',
  schemeChoice: 'default', schemeId: null,
} satisfies api.SubscriptionConfirmation

const push = vi.fn()

async function mkRouter(): Promise<Router> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div/>' } },
      { path: '/profile/credentials', component: { template: '<div/>' } },
    ],
  })
  router.push('/')
  await router.isReady()
  router.push = push as never   // 断言用:捕获跳转
  return router
}

function mountCard(
  data: Partial<api.FunctionCardData> = {},
  router: Router,
  size: 'S' | 'M' | 'L' = 'M',
) {
  vi.mocked(api.fetchFunctionCards).mockResolvedValue([
    { id: 'fn:9', name: '我的待办', cronText: '每 5 分钟', ...data },
  ] as never)
  return mount(FunctionCard, {
    global: {
      plugins: [router],
      provide: {
        [workbenchCardDefKey]: ref(DEF),
        [cardSizeKey]: ref<'S' | 'M' | 'L'>(size),
      },
      stubs: { RouterLink: true },
    },
  })
}

describe('FunctionCard — 个人侧订阅/自管面(W2/W3)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('未订阅的个人卡:订阅确认入口;确认后订阅接口被调', async () => {
    vi.mocked(api.fetchSubscriptionSummary).mockResolvedValue({
      fingerprint: 'fp', schemeUid: null,
      confirmation: { ...CONFIRMATION },
      steps: [], authAliases: [], baseUrls: {},
      datasetName: null, cron: '*/5 * * * *',
    })
    vi.mocked(api.subscribeIntegrationTask).mockResolvedValue({ } as never)
    const w = mountCard({ state: 'none' }, await mkRouter())
    await flushPromises()
    expect(w.find('[data-testid="fn-card-fn:9-unsub"]').exists()).toBe(true)
    await w.find('[data-testid="fn-card-fn:9-subscribe"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="sub-dialog"]').exists()).toBe(true)
    await w.find('[data-testid="sub-confirm"]').trigger('click')
    await flushPromises()
    expect(api.subscribeIntegrationTask)
      .toHaveBeenCalledWith(9, { ...CONFIRMATION, execConfigId: null }, 'fp')
    w.unmount()
  })

  it('待确认(内容已变更):重新确认入口;本人暂停:恢复入口', async () => {
    vi.mocked(api.fetchSubscriptionSummary).mockResolvedValue({
      fingerprint: 'fp', schemeUid: null,
      confirmation: { ...CONFIRMATION },
      steps: [], authAliases: [], baseUrls: {},
      datasetName: null, cron: '*/5 * * * *',
    })
    const w = mountCard({ state: 'paused', pausedReason: 'template_changed' }, await mkRouter())
    await flushPromises()
    expect(w.find('[data-testid="fn-card-fn:9-gate"]').text())
      .toContain('模板内容已变更')
    await w.find('[data-testid="fn-card-fn:9-reconfirm"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="sub-dialog"]').exists()).toBe(true)
    w.unmount()

    const m = mountCard({ state: 'paused', pausedReason: 'manual' }, await mkRouter())
    await flushPromises()
    expect(m.find('[data-testid="fn-card-fn:9-gate"]').text()).toContain('已由你暂停')
    vi.mocked(api.resumeMySubscription).mockResolvedValue({ } as never)
    await m.find('[data-testid="fn-card-fn:9-resume"]').trigger('click')
    await flushPromises()
    expect(api.resumeMySubscription).toHaveBeenCalledWith(9)
    m.unmount()
  })

  it('W3 凭证角标可点 → 跳「我的凭证」并带缺失别名定位', async () => {
    const w = mountCard({
      state: 'paused', pausedReason: 'missing_credential',
      missingCredentials: ['gitlab'],
    }, await mkRouter())
    await flushPromises()
    expect(w.find('[data-testid="fn-card-fn:9-badge"]').text())
      .toContain('缺凭证')
    await w.find('[data-testid="fn-card-fn:9-badge"]').trigger('click')
    expect(push).toHaveBeenCalledWith({
      path: '/profile/credentials', query: { q: 'gitlab' },
    })
    w.unmount()
  })

  it('W4 连续失败自动暂停:启动门面(次数)+ 启动即恢复', async () => {
    vi.mocked(api.resumeMySubscription).mockResolvedValue({ } as never)
    const w = mountCard({
      state: 'paused', pausedReason: 'fail_streak', failStreak: 5,
    }, await mkRouter())
    await flushPromises()
    expect(w.find('[data-testid="fn-card-fn:9-gate"]').text())
      .toContain('连续失败 5 次')
    await w.find('[data-testid="fn-card-fn:9-restart"]').trigger('click')
    await flushPromises()
    expect(api.resumeMySubscription).toHaveBeenCalledWith(9)
    w.unmount()
  })

  it('复核 §3.1 scope_denied 门面(C1 退役后口径:场景非公共):出「启动」;token_revoked 无门面', async () => {
    vi.mocked(api.resumeMySubscription).mockResolvedValue({ } as never)
    const a = mountCard({
      state: 'paused', pausedReason: 'scope_denied', canManage: true,
    }, await mkRouter())
    await flushPromises()
    expect(a.find('[data-testid="fn-card-fn:9-gate"]').text())
      .toContain('场景非公共')
    // 平台模式文案已退役(C1),卡上不得再现
    expect(a.find('[data-testid="fn-card-fn:9-gate"]').text())
      .not.toContain('平台模式')
    await a.find('[data-testid="fn-card-fn:9-restart"]').trigger('click')
    await flushPromises()
    expect(api.resumeMySubscription).toHaveBeenCalledWith(9)
    a.unmount()

    // token_revoked 的恢复路径是处置令牌(后端 409 拒恢复),
    // 卡上不出启动门面(v4 D25;v3 grant_revoked 已随存储退役)
    const g = mountCard({
      state: 'paused', pausedReason: 'token_revoked',
    }, await mkRouter())
    await flushPromises()
    expect(g.find('[data-testid="fn-card-fn:9-gate"]').exists()).toBe(false)
    expect(g.find('[data-testid="fn-card-fn:9-restart"]').exists()).toBe(false)
    // 角标点名具体原因(单源表 PAUSED_REASON_TEXT),不再兜底「已暂停」
    expect(g.find('[data-testid="fn-card-fn:9-badge"]').text())
      .toContain('令牌已吊销')
    g.unmount()
  })

  it('H3 holder_inactive 门面:账号停用期间暂停 → 出「启动」,不说「已由你暂停」', async () => {
    vi.mocked(api.resumeMySubscription).mockResolvedValue({ } as never)
    const w = mountCard({
      state: 'paused', pausedReason: 'holder_inactive', canManage: true,
    }, await mkRouter())
    await flushPromises()
    const gate = w.find('[data-testid="fn-card-fn:9-gate"]')
    expect(gate.exists()).toBe(true)
    expect(gate.text()).toContain('账号停用')
    expect(gate.text()).not.toContain('已由你暂停')
    await w.find('[data-testid="fn-card-fn:9-restart"]').trigger('click')
    await flushPromises()
    expect(api.resumeMySubscription).toHaveBeenCalledWith(9)
    w.unmount()
  })

  it('W4 L 档在跑的卡:「暂停」入口;已暂停不出', async () => {
    vi.mocked(api.pauseMySubscription).mockResolvedValue({ } as never)
    const w = mountCard({ state: 'idle' }, await mkRouter(), 'L')
    await flushPromises()
    const btn = w.find('[data-testid="fn-card-fn:9-pause"]')
    expect(btn.exists()).toBe(true)
    await btn.trigger('click')
    await flushPromises()
    expect(api.pauseMySubscription).toHaveBeenCalledWith(9)
    w.unmount()

    const p = mountCard(
      { state: 'paused', pausedReason: 'manual' }, await mkRouter(), 'L')
    await flushPromises()
    expect(p.find('[data-testid="fn-card-fn:9-pause"]').exists()).toBe(false)
    p.unmount()
  })
})
